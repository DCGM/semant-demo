import openai
import langchain_google_genai 
from fastapi import HTTPException
from time import time

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.messages import HumanMessage, AIMessage

#from langchain_community.tools import DuckDuckGoSearchRun   #Tavily can be used as well but it requires API key
from ddgs import DDGS
import uuid

from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, START, END

import logging
import re
import json
import asyncio
from datetime import datetime
from typing import Any, TypedDict

from pydantic import BaseModel

from semant_demo.adapters.llm.usage import LlmRequestRefused
from semant_demo.core.errors import ServiceUnavailableError
from semant_demo.features.rag.citations import check_citations
from semant_demo.features.rag.registry import BaseRag, register_rag_class
from semant_demo.config import Config
from semant_demo.features.search.schemas import SearchResultChunk, SearchType
from semant_demo.features.documents.schemas import Document
from semant_demo.features.rag.schemas import RagRequest, RagResponse, ExplainRequest
from semant_demo.features.search.scoped import ChunkRetriever, Narrowing
#import prompts from prompt file
from semant_demo.features.rag.pipelines.incremental_rag_prompts import *

logger = logging.getLogger(__name__)


def web_source(result: dict) -> SearchResultChunk:
    """A web search result (``body``, ``title``, ``href``) as a source of one answer (#370).

    Each result has ids of its own, made up for this answer: they identify it among the
    answer's sources and name no corpus document (``origin="web"``)."""
    source_id = uuid.uuid4()
    title = result.get("title") or "DuckDuckGo Search"
    return SearchResultChunk(
        id=source_id, title=title, start_page_id=source_id, from_page=0, to_page=0, order=0,
        text=result["body"], document=source_id, origin="web",
        document_object=Document(id=source_id, title=title, url=result.get("href") or None))


async def gather_or_cancel(aws) -> list:
    """``asyncio.gather``, but when one awaitable fails the others are cancelled and awaited
    before its exception is raised, so no model call outlives the LLM operation counting it."""
    tasks = [asyncio.ensure_future(a) for a in aws]
    try:
        return await asyncio.gather(*tasks)
    except BaseException:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise


# Internal state of the adaptive RAG graph.
class ExtractedMetadata(BaseModel):
    min_year: int | None = None
    max_year: int | None = None
    min_date: datetime | None = None
    max_date: datetime | None = None
    language: str | None = None


class AdaptiveRagState(TypedDict):
    language: str | None  # ces, des, eng, ...
    question: str
    original_question: str
    queries: list[str]
    context_sufficient: bool
    history: list[Any]
    documents: list[Any]
    generation: str
    metadata: ExtractedMetadata
    metadata_extraction_allowed: bool
    retrieval_iteration_counter: int
    generation_iteration_counter: int
    feedback: str
    web_search_performed: bool
    # Off in a side-panel chat (#986): its answer stays within the chat's scope.
    web_search_allowed: bool


@register_rag_class
class IncrementalAdaptiveRagGenerator(BaseRag):
    supports_history = True
    supports_explain = True
    uses_previous_sources = True
    supports_web_search = True

    def __init__(self, global_config: Config, param_config, llm=None):
        super().__init__(global_config, param_config, llm)

        #multilanguage prompt
        self.identify_language_prompt = ChatPromptTemplate.from_messages(identify_language_prompt_template)
        self.identify_language_prompt_answer = ChatPromptTemplate.from_messages(identify_language_answer_prompt_template)
        self.check_sufficient_context_prompt = ChatPromptTemplate.from_messages(check_sufficient_context_prompt_template)
        
        #prompts for different nodes based on language, if language is not supported default to eng
        # in the future we can create different prompts for different languages - simply by adding them to the dictionary with corresponding key
        self.prompts = {
            "ces" : {
                "history_transformation" : ChatPromptTemplate.from_messages(cze_refrase_question_from_history_prompt_template),
                "generate_no_history" : ChatPromptTemplate.from_messages(cze_answer_question_prompt_template),
                "generate_with_history" : ChatPromptTemplate.from_messages(cze_answer_question_with_history_prompt_template),
                "multiquery" : ChatPromptTemplate.from_messages(cze_multiquery_prompt_template),
                "grade_context" : ChatPromptTemplate.from_messages(cze_context_grader_prompt_template),
                "grade_generation" : ChatPromptTemplate.from_messages(cze_generation_grader_prompt_template),
                "extract_keyword" : ChatPromptTemplate.from_messages(cze_extract_keyword_prompt),
                "extract_metadata" : ChatPromptTemplate.from_messages(cze_extract_metadata_from_question_template),
                "hyde" : ChatPromptTemplate.from_messages(cze_hyde_prompt_template),
                "consider_web" : ChatPromptTemplate.from_messages(cze_consider_web_search_prompt),
                "explain_selected_text" : ChatPromptTemplate.from_messages(cze_explain_selected_text_prompt_template)

            },
            "eng" : {
                "history_transformation" : ChatPromptTemplate.from_messages(eng_refrase_question_from_history_prompt_template),
                "generate_no_history" : ChatPromptTemplate.from_messages(eng_answer_question_prompt_template),
                "generate_with_history" : ChatPromptTemplate.from_messages(eng_answer_question_with_history_prompt_template),
                "multiquery" : ChatPromptTemplate.from_messages(eng_multiquery_prompt_template),
                "grade_context" : ChatPromptTemplate.from_messages(eng_context_grader_prompt_template), 
                "grade_generation" : ChatPromptTemplate.from_messages(eng_generation_grader_prompt_template),
                "extract_keyword" : ChatPromptTemplate.from_messages(eng_extract_keyword_prompt),
                "explain_selected_text" : ChatPromptTemplate.from_messages(eng_explain_selected_text_prompt_template),
                "extract_metadata" : ChatPromptTemplate.from_messages(eng_extract_metadata_from_question_template),
                "hyde" : ChatPromptTemplate.from_messages(eng_hyde_prompt_template)
            }
        }

        self.output_parser = StrOutputParser()
        #create model instance (maybe create different model to different tasks in the future)
        # num_ctx applies to Ollama tiers only (as before).
        self.model = self.chat_model(temperature=param_config.get("temperature") or 0.0, context_size=16384)

        #extract metadata model
        self.extract_model = self._create_extract_model()

        #search parameters
        self.chunk_limit = param_config.get("chunk_limit", 5)
        self.alpha = param_config.get("alpha", 0.5)
        self.search_type = param_config.get("search_type", "hybrid")
        #load and build graph
        self.max_retries = param_config.get("max_retries", 3)
        self.web_search_enabled = param_config.get("web_search_enabled", False)
        self.metadata_extraction_allowed = param_config.get("metadata_extraction_allowed", True)
        #build
        self.workflow = self._build_rag()
        self.rag = self.workflow.compile()


    def _create_extract_model(self):
        return self.model
    
    #obtain prompt based on language, if language is not supported return default (ces) prompt
    def _get_prompt_by_language(self, node_type: str, language: str):
        lang_dict = self.prompts.get(language, self.prompts.get("ces"))
        return lang_dict.get(node_type, self.prompts["ces"].get(node_type))


     # create the graph
     # definition of nodes, edges and conditional edges (cycles) - this is where the logic of RAG is defined
    def _build_rag(self):
        #define nodes
        workflow = StateGraph(AdaptiveRagState)
        workflow.add_node("detect_language", self.node_detect_language)
        workflow.add_node("transform_history", self.node_history_transformation)
        workflow.add_node("check_context", self.node_check_context)
        workflow.add_node("start_retrieval_branch", lambda state: state)
        workflow.add_node("extract_metadata", self.node_extract_metadata)
        workflow.add_node("multi_query", self.node_multi_query)
        workflow.add_node("retrieve", self.node_retrieve)
        workflow.add_node("grade_context", self.node_grade_context)
        workflow.add_node("generate", self.node_generate)
        workflow.add_node("grade_generation", self.node_grade_generation)
        workflow.add_node("web_search", self.node_web_search)

        #define edges
        workflow.add_edge(START, "detect_language")

        workflow.add_edge("detect_language", "transform_history")
        workflow.add_edge("transform_history", "check_context")
    
        workflow.add_edge("start_retrieval_branch", "multi_query")
        workflow.add_edge("start_retrieval_branch", "extract_metadata")

        workflow.add_edge("extract_metadata", "retrieve")
        workflow.add_edge("multi_query", "retrieve")

        workflow.add_edge("retrieve", "grade_context")

        workflow.add_edge("generate", "grade_generation")
        workflow.add_edge("web_search", "generate")

        #conditional edges - cycles
        workflow.add_conditional_edges(
            "check_context",
            self.decide_after_check,
            {
                "sufficient" : "generate",
                "insufficient" : "start_retrieval_branch"
            }
        )

        workflow.add_conditional_edges(
            "grade_context",
            self.after_context_grade,
            {
                "generate" : "generate",
                "web_search" : "web_search",
                "transform" : "start_retrieval_branch"
            }
        )

        workflow.add_conditional_edges(
            "grade_generation",
            self.decide_after_generation,
            {
                "finish": END,
                "web_search" : "web_search",
                "retry" : "start_retrieval_branch"
            }
        )
        return workflow
    
#--- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- ---

    # creation of the chain
    def _create_chain(self, model, prompt):    
        return prompt | model | self.output_parser
    
    # function to get history prompt in desire format
    def _get_prompt_history(self, history: list):
        prompt_history = []
        for msg in history:
            if msg['role'] == 'user':
                prompt_history.append(HumanMessage(content=msg['content']))
            elif msg['role'] == 'assistant':
                prompt_history.append(AIMessage(content=msg['content']))
        return prompt_history
    
    # function to extract important information from db doc
    def _get_clean_doc(self, doc) -> str:
        doc_info = doc.document_object
        title = getattr(doc_info, "title", "Unknown titel")
        year = getattr(doc_info, "yearIssued", "Unknown year")
        clean_doc = f"DOCUMENT/DOKUMENT: {title} (Year issued/Rok vydání: {year}) "
        clean_doc = clean_doc + f"CONTENT/OBSAH: " + str(doc.text.replace('\\n', ' '))

        return clean_doc

    #function that converts incomming search results to desired format
    def _format_weaviate_context(self, results: list[SearchResultChunk]) -> str:
        snippets = []
        for i, res in enumerate(results):
            clean_text = self._get_clean_doc(res)
            snippets.append(f"\n---SOURCE [doc{i+1}] START ---\n{clean_text}\n--- SOURCE [doc{i+1}] END ---")
        return ("\n".join(snippets))
    
#--- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- ---
    # retrieval node
    # use to get relevant documents from database based on question, history and metadata (if extracted)
    # The request's retriever comes in the run's config (``rag_request``), not from the shared instance.
    async def node_retrieve(self, state: AdaptiveRagState, config: RunnableConfig):
        retrieve: ChunkRetriever = config["configurable"]["retrieve"]
        try:
            #get metadata
            metadata = state.get("metadata", {})
            iteration = state.get("retrieval_iteration_counter", 0)

            limit = self.chunk_limit
            alpha = self.alpha
            use_hyde_embedding = False
            # mimick basic rag retrieval in the first iteration
            if (iteration == 0):
                limit = 5
            # multiquery approach in second iteration
            elif (iteration == 1):
                limit = self.chunk_limit
            elif (iteration == 2):  # hyde
                #use document embedding instead of query embedding
                # using higher alpha because semantic search is preferred in this case
                limit = 10
                use_hyde_embedding = True
                alpha = 0.9

            logger.debug("HyDE embedding used: %s", use_hyde_embedding)

            #load all question variants
            queries = state.get("queries", [])
            if not queries:
                queries = [state["question"]]

            #create db search request
            async def single_search(query):
                return await retrieve.search(
                    query, limit=limit, mode=SearchType(self.search_type), alpha=alpha,
                    narrowing=Narrowing(min_year=metadata.get("min_year"), max_year=metadata.get("max_year"),
                                        min_date=metadata.get("min_date"), max_date=metadata.get("max_date"),
                                        language=metadata.get("language")),
                    hyde=use_hyde_embedding)

            #call in parallel
            search_tasks = [single_search(query) for query in queries]
            search_responses = await gather_or_cancel(search_tasks)
            
            #remove duplicities and put it together
            unique_chunks = {}
            for results in search_responses:
                for chunk in results:
                    chunk_id = getattr(chunk, "id", None)
                    if chunk_id not in unique_chunks:
                        unique_chunks[chunk_id] = chunk

            all_chunks = list(unique_chunks.values())
            all_chunks = all_chunks[:10]

            counter_value = state.get("retrieval_iteration_counter", 0) + 1

            return  {"documents" : all_chunks, 
                    "retrieval_iteration_counter" : counter_value
                    }
        except ServiceUnavailableError:
            raise  # the search is unavailable (#986): the answer fails with its message
        except Exception as e:
            logger.error("RAG retrieval failed: %s", type(e).__name__)
            counter_value = state.get("retrieval_iteration_counter", 0) + 1
            return  {"documents" : [], 
                    "retrieval_iteration_counter" : counter_value
                    }
    
    # funciton called at the beggining of the graph
    # detect language of the question to use best prompts
    # default is eng
    async def node_detect_language(self, state: AdaptiveRagState):
        chain = self._create_chain(model=self.model, prompt=self.identify_language_prompt)
        result = await chain.ainvoke({"question_string" : state["question"]})
        clean_result = re.sub(r'```json|```', '', result).strip()
        try:
            graded_doc = json.loads(clean_result)
            language = graded_doc.get("language", "eng").lower()
            logger.debug("Detected language: %s", language)
        except Exception:
            return {"language" : "eng"}
        return {"language" : language}


    #rephrase question to search desired data in database
    # this node enables having a converstation with RAG system
    async def node_history_transformation(self, state: AdaptiveRagState):
        if (state["history"]):
            #create desired chain
            prompt = self._get_prompt_by_language("history_transformation", state["language"])
            chain = self._create_chain(model=self.model, prompt=prompt)

            #convert history into desired format
            prompt_history = self._get_prompt_history(state["history"])

            correct_question = await chain.ainvoke({
                "question_string" : state["original_question"],
                "prompt_history" : prompt_history
            })


            return {"question" : correct_question}
        else:
            return {"question" : state["original_question"]}

    # node to check if the context from previous interraction is sufficent to answer new question
    # it helps to answer more quicker if the question is related to previous one and the context is still relevant    
    async def node_check_context(self, state: AdaptiveRagState):
        if (state["history"] and state["documents"]):
            chain = self._create_chain(model=self.model, prompt=self.check_sufficient_context_prompt)
            context = self._format_weaviate_context(state["documents"])
            result  = await chain.ainvoke({
                "context_string" : context,
                "question_string" : state["question"]
            })
            if ("yes" in result.lower()):
                return {"context_sufficient" : True}

        return {"context_sufficient" : False}
            
    # function to decide after context check if we should start retrieval or we can skip it and generate answer right away
    def decide_after_check(self, state: AdaptiveRagState):
        if (state["context_sufficient"] == True):
            logger.debug("Previous context is sufficient, skipping DB search")
            return "sufficient"
        else:
            logger.debug("Starting DB search")
            return "insufficient"

    # node to extract metadata from question
    # extracts year and language information
    # note: language is in library format (ces, eng...) - NOT cs, en...
    async def node_extract_metadata(self, state: AdaptiveRagState):
        if state.get("retrieval_iteration_counter", 0) == 1:
            if (state["metadata_extraction_allowed"] == True):
                logger.debug("Extracting metadata for multi-query search")
                language = state.get("language", "ces")
                prompt = self._get_prompt_by_language("extract_metadata", language)
                chain =  self._create_chain (model=self.extract_model, prompt=prompt)
                result = await chain.ainvoke({"question_string" : state["question"]})
                clean_result = re.sub(r'```json|```', '', result).strip()
                try:
                    metadata = json.loads(clean_result)
                    metadata_structured = {
                        "min_year" : (int(metadata.get("min_year")) - 5) if metadata.get("min_year") else None,
                        "max_year" : (int(metadata.get("max_year")) + 5) if metadata.get("max_year") else None,
                        "language" : metadata.get("language")
                    }
                    return {"metadata" : metadata_structured}
                except Exception:
                    return {"metadata" : {}}
        if state.get("metadata", {}) != {}:
            return {"metadata" : state["metadata"]}

        return {"metadata" : {}}
    
    # retrive strategy node
    # first iteration is simple retrieval, second use multiquer with step-back approach and thirs uses hyde
    async def node_multi_query(self, state: AdaptiveRagState):
        iteration = state.get("retrieval_iteration_counter", 0)
        language = state.get("language", "ces")
        #first time try simple retrieve
        if (iteration == 0):
            return {"queries" : [state["question"]]}
        
        elif (iteration == 2): # hyde
            logger.debug("Retrieval mode: HyDE")

            prompt = self._get_prompt_by_language("hyde", language)
            chain = self._create_chain(model = self.model, prompt = prompt)
            hyde = await chain.ainvoke({"question_string" : state["question"]})

            return {"queries" : [hyde]}

        else:
            #multiple query generation
            logger.debug("Retrieval mode: multi-query")

            prompt = self._get_prompt_by_language("multiquery", language)
            chain = self._create_chain(model = self.model, prompt = prompt)
            result_raw = await chain.ainvoke({"question_string" : state["question"]})

            # simple parser
            queries = [line.strip().lstrip("0123456789.- ") for line in result_raw.split("\n") if len(line.strip()) > 5]
            queries = queries[:3]

            if state["question"] not in queries:
                    queries.append(state["question"])

            return {"queries" : queries}

    # grade retrieved documents
    # filtrate docs which were asssigned as not relevant to lower probability of halucunations
    async def node_grade_context(self, state: AdaptiveRagState):
        #first basic rag query
        if (len(state["documents"]) <= 5 or state["retrieval_iteration_counter"] == 1):
            return {"documents": state["documents"]}
        
        logger.debug("Grading %d retrieved documents", len(state['documents']))

        language = state.get("language", "ces")
        prompt = self._get_prompt_by_language("grade_context", language)
        chain = self._create_chain(model=self.model, prompt=prompt)

        async def grader_single_doc(doc):
            clean_doc = self._get_clean_doc(doc)
            result_raw = await chain.ainvoke({
                "question_string" : state["question"],
                "document" : clean_doc
            })

            clean_result = re.sub(r'```json|```', '', result_raw).strip()
            try:
                graded_doc = json.loads(clean_result)
                score = graded_doc.get("binary_score", "no").lower()
                if "yes" in score:
                    return doc
            except Exception:
                return doc
            return None
            
        #call in parallel
        grade_tasks = [grader_single_doc(doc) for doc in state["documents"]]
        doc_responses = await gather_or_cancel(grade_tasks)

        #remove None
        filtered_documents = [doc for doc in doc_responses if doc is not None]
        

        #if relevant return documents (in original textchunk format)
        logger.debug("Relevant documents: %d of %d", len(filtered_documents), len(state["documents"]))
        
        filtered_documents = filtered_documents[:5]
        return {"documents" : filtered_documents}
    
    # choose path base on previous decision of context grader node
    # if no relevant documents were found go straight to web search if enabled to make pipe more effective
    def after_context_grade (self, state: AdaptiveRagState):
        ret_count = state.get("retrieval_iteration_counter", 0)
        if (state["documents"] and len(state["documents"]) > 0):
            return "generate"
        
        logger.debug("Router: no relevant documents in iteration %s", ret_count)

        if ret_count < self.max_retries: 
            return "transform"
        
        if self._may_search_web(state) and not state.get("web_search_performed"):
            return "web_search"

        return "generate"

    # generate an answer
    # there are two different prompts based on if there is history or not
    async def node_generate(self, state: AdaptiveRagState):
        language = state.get("language", "ces")
        
        #join snippets
        final_context = self._format_weaviate_context(state["documents"])
        logger.debug("Context length: %d chars", len(final_context))

        if (state["history"]):  #if there is history use different prompt which include history in the input
            prompt = self._get_prompt_by_language("generate_with_history", language)
            chain = self._create_chain(model=self.model, prompt=prompt)
            #get history in desired format
            prompt_history = self._get_prompt_history(state["history"])

            answer = await chain.ainvoke({
                "context_string" : final_context,
                "original_question" : state["original_question"],
                "question_string" : state["question"],
                "prompt_history" : prompt_history
            })
        else: # if there is no history use simpler prompt
            prompt = self._get_prompt_by_language("generate_no_history", language)
            chain = self._create_chain(model=self.model, prompt=prompt)
            answer = await chain.ainvoke({
                "context_string" : final_context,
                "question_string" : state["question"]
            })


        return {"generation": answer}
    
    # grade generated answer
    # if the answer is not sufficient route back to retrieval with multiquery or hyde to get more relevant documents and generate again
    async def node_grade_generation (self, state: AdaptiveRagState):
        gen_value = state.get("generation_iteration_counter", 0) + 1
        language = state.get("language", "ces")
        prompt = self._get_prompt_by_language("grade_generation", language)
        chain = self._create_chain(model=self.model, prompt=prompt)

        #this is grading base on question and answer --> should effect answer relevancy metrics and maybe context recall/precision
        try:
            result_raw = await chain.ainvoke({
                "question": state["question"],
                "answer": state["generation"]
            })
            clean_result = re.sub(r'```json|```', '', result_raw).strip()
            decision = json.loads(clean_result)
            
            if decision.get("is_complete") == "no":
                logger.debug("Answer graded incomplete, retrying")
                return {"feedback": "insufficient", "generation_iteration_counter": gen_value}
            else:
                return {"feedback": "supported", "generation_iteration_counter": gen_value}
            
        except Exception as e:
            logger.debug("Answer grading failed (%s), finishing", type(e).__name__)
            return {"feedback": "supported", "generation_iteration_counter": gen_value}

    def _may_search_web(self, state: AdaptiveRagState) -> bool:
        """Web search is configured and the request allows it (``RagRequest.web_search_allowed``)."""
        return self.web_search_enabled and state.get("web_search_allowed", True)

    # decide where to go based on answer grading
    def decide_after_generation (self, state: AdaptiveRagState):
        retrieval_count = state.get("retrieval_iteration_counter", 0)
        web_search_done = state.get("web_search_performed", False)
        if state["feedback"] == "supported":
            logger.debug("Answer graded satisfactory")
            return "finish"
        if (retrieval_count < self.max_retries):    #max tries
            logger.debug("Retrying with multi-query or HyDE")
            return "retry"
        if not web_search_done and self._may_search_web(state):  # web search fallback
            return "web_search"
        
        return "finish"
    
    # internet fallback node
    # very helpful if database is lacking information about the question topic
    async def node_web_search (self, state: AdaptiveRagState):
        logger.debug("Extracting keywords for web search")

        search_queries = [state["question"]]
        # extract keywords from question to expand search
        try:
            language = state.get("language", "ces")
            prompt = self._get_prompt_by_language("extract_keyword", language)
            chain = self._create_chain(model=self.model, prompt=prompt)

            keywords_raw = await chain.ainvoke({"question": state["question"]})
            keywords = keywords_raw.replace(",", " ").strip()

            search_queries = [keywords, state["question"]]
        except Exception as e:
            logger.warning("Rewriting web search queries failed: %s", type(e).__name__)

        logger.debug("Searching the web with DuckDuckGo")

        try:
            def ddg(queries):
                # The results of all queries, each text once (the first result with it).
                unique_results = {}
                with DDGS() as ddgs:
                    for q in queries:
                        for r in ddgs.text(q, max_results = 8):
                            unique_results.setdefault(r["body"], r)
                return list(unique_results.values())

            search_result = await asyncio.to_thread(ddg, search_queries)
            search_chunks = [web_source(result) for result in search_result]
            logger.debug("Web search returned %d results", len(search_chunks))
            return {"documents" : search_chunks, "web_search_performed" : True, "feedback" : "supported"}
                
        except Exception as e:
            logger.debug("Web search failed: %s", type(e).__name__)
            return {"web_search_performed" : True, "feedback" : "supported"}


    #--- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- ---

    #method that is implemented in base rag class - basicly just preprocessing of request and calling generate method
    async def rag_request(self, request: RagRequest, retrieve: ChunkRetriever) -> RagResponse:
        # get history and previous documents from request
        previous_documents = []
        if request.history:
            history_preprocessed = [msg.model_dump() for msg in request.history]
            previous_documents = request.previous_documents
        else:
            history_preprocessed = []

        # call rag graph
        try:
            t1 = time()

            intial_state_values = {
                "original_question" : request.question,
                "question" : request.question,
                "queries" : [],
                "context_sufficient" : False,
                "history": history_preprocessed,
                "documents": previous_documents,
                "metadata": {},
                "retrieval_iteration_counter": 0,
                "generation_iteration_counter": 0,
                "metadata_extraction_allowed": self.metadata_extraction_allowed,
                "feedback": "",
                "web_search_performed" : False,
                "web_search_allowed": request.web_search_allowed,
            }
            
            config = {"recursion_limit" : 50, "configurable": {"retrieve": retrieve}}

            generated_result = await self.rag.ainvoke(intial_state_values, config=config)

            time_spent = time() - t1

        except (LlmRequestRefused, ServiceUnavailableError):
            # Refused by the server before sending (missing key, oversized input, call limit), or the
            # scope's search is unavailable (#986): the chat shows their own message.
            raise
        except (openai.AuthenticationError, langchain_google_genai.chat_models.ChatGoogleGenerativeAIError) as e:
            logger.warning("RAG provider rejected the API key: %s", type(e).__name__)
            raise HTTPException(status_code=401, detail="Invalid API key.")
        except Exception as e:
            logger.error(f"RAG error: calling the {self.param_config.get('tier') or 'default'} model tier: {type(e).__name__}")
            raise HTTPException(status_code=503, detail="RAG error: Service is not avalaible.")

        answer_id = str(uuid.uuid4())
        # The answer cites [docN] by position in the documents it was generated from.
        check_citations(generated_result["generation"], len(generated_result["documents"]), "incremental")

        # answer in required format
        return RagResponse(
            rag_answer=generated_result["generation"].strip(),
            sources=generated_result["documents"],
            time_spent=time_spent,
            response_id= answer_id
        )
    
    #--- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- --- ---
    # explain selection method
    # method to explain specific part of the answer based on selected text and sources used for generation
    async def explain_selection(self, request : ExplainRequest):
        reason = self.explanation_unavailable(request)
        if reason is not None:
            return {"explanation": reason}

        full_answer = request.full_answer
        sources_raw = request.sources
        selected_text = request.selected_text
        history_preprocessed = []

        if request.history:
            history_preprocessed = [msg.model_dump() for msg in request.history]
        
        # should not occure but there was problem with it once, this should prevent it
        if history_preprocessed:
            last_msg = history_preprocessed[-1]
            role = last_msg.get("role", "")
            if (role == "user"):
                history_preprocessed.pop() # remove last user message

        context = self._format_weaviate_context(sources_raw)

        # detect language
        language = "eng"
        chain = self._create_chain(model=self.model, prompt=self.identify_language_prompt_answer)
        result = await chain.ainvoke({"text_string" : full_answer})
        clean_result = re.sub(r'```json|```', '', result).strip()
        try:
            graded_doc = json.loads(clean_result)
            language = graded_doc.get("language", "eng").lower()
            logger.debug("Detected language: %s", language)
        except Exception:
            language = "eng"

        # explain selection
        prompt = self._get_prompt_by_language("explain_selected_text", language)

        chain = self._create_chain(model=self.model, prompt=prompt)
        result = await chain.ainvoke({
            "full_answer" : full_answer,
            "context_string" : context,
            "selected_text" : selected_text,
            "prompt_history" : history_preprocessed
        })
        return {"explanation" : result}

    def explanation_unavailable(self, request: ExplainRequest) -> str | None:
        if not request.selected_text.strip():
            return "Cannot explain because no text was selected."

        if not request.full_answer.strip():
            return "Cannot explain this selection because the answer is empty."

        if not request.sources:
            return "Cannot explain this selection because no sources are available."

        return None
