---
group: AI assistance
order: 80
sources:
  - docs/CHAT.md
  - docs/AI_SERVICES.md
  - semant_demo_frontend/src/features/chat/ScopedChatPanel.vue
  - semant_demo_frontend/src/features/annotations/SpanDiscussionPanel.vue
---

# Use AI assistance

Use AI to get an overview, compare passages or suggest places to investigate. Keep the
source text beside the answer: a useful explanation still needs evidence you can inspect.
You can also [search](search.md), read, annotate and export manually.

## Choose what to ask about

Choose the place that contains your evidence before asking the question.

| Your question concerns… | Where to ask | What the assistant can use |
| --- | --- | --- |
| The public corpus | **Chat Assistant** in the main navigation | Public documents, including when you are signed in. Your private collections are not included. |
| Results of a search | **Document search → Passages → AI Chat** | Checked results, or the search's entire ranked result set when nothing is checked, including results you have not loaded yet. |
| A research collection | Open the collection, then **AI Chat** on a tab such as **Overview** | Passages included in that collection, and information such as its tags, document list and statistics. |
| A document in a collection | Open it from **Documents & tagging**, then **AI Chat** | That document's included passages. Opening surrounding text in the reader does not add it to this chat's scope. |
| One annotation | Open its row in **Annotations**, then **AI Chat**, or use **Discuss with AI** on an annotation in the reader | The marked text, its tag definition and surrounding text. Surrounding text can extend beyond passages saved in the collection. |

The **Annotations** tab's chat discusses the open annotation. Checking several rows does
not turn it into a conversation about the selection.

## Ask a question you can check

1. In **Chat Assistant**, use the question box below the conversation. For a contextual
   chat, open **AI Chat** and read the sentence beginning **Asking about…**. In Search,
   check only the passages you want to compare, or clear the selection to use the result set.
2. Ask one concrete question. For example: “What reasons do these passages give for
   migration? Distinguish reasons stated in the sources from your interpretation.”
3. Wait for the answer to finish. Read any note underneath it about which passages were
   used.
4. Open its citations, such as **S1**, and read the surrounding source text. In Search,
   the citation opens the **Document** panel; in a collection document it takes you to the
   passage in the reader. On **Chat Assistant**, **Sources** lists the answer's sources.
5. Follow up about a particular difference or an unsupported claim. Save the evidence you
   intend to use in your [collection](collections.md) or [annotations](annotations.md).

In a collection document, selecting text or opening an annotation can focus your next
typed question. Check the **Asking about the selection/annotation** indicator. Close that
indicator to ask about the document again. **Summarize briefly** and **Summarize in detail**
summarize the document's included passages, rather than just the highlighted text.

Start with **Standard**. The **Strategy: … → Change** link offers other answering methods;
on **Chat Assistant** they appear under **RAG configuration**. The selector says when a
method answers each question independently. Changing it on that page resets the conversation.
On **Chat Assistant**, some configurations can use web sources; check whether a citation leads to a corpus
document or an external page.

## Understand how much was read

The set you ask about and the evidence used for one answer can differ. A large document,
collection or search result set may be searched for relevant passages instead of being read
in full. A summary may cover only the beginning of the chosen set. Use the coverage note
to decide whether the answer supports your intended comparison.

Search chat may also read neighbouring text around a result. That text helps explain the
passage but need not match your search filters. A citation still points to the result;
opening it does not change your checked selection. Inspect the context before attributing
a statement to a particular language, period or category of results.

An answer with no usable passages provides no evidence from the chosen sources. Narrow
the question, choose a smaller set, or return to search and inspect the sources yourself.
A fluent answer is not proof that the material was covered, or that a citation supports
every claim beside it.

## Generate and review annotation proposals

In a collection document, open **AI Tagging**, choose the tags to look for, then **Run AI**.
**Optimized** chooses promising passages; **Thorough** examines every included passage of
that document. Neither guarantees that every occurrence will be found. Clear tag definitions
and examples help make the task meaningful.

Read each proposal in context before confirming it. Reject irrelevant proposals and correct
boundaries or tags where needed; see [Annotate and compare evidence](annotations.md).
**Cancel**, a lost connection or an exhausted allowance can leave a partly completed run.
Already saved proposals remain. Check the run's outcome and existing proposals before
running it again: another run can create duplicates.

## Keep useful work and manage your allowance

The stop button (**Stop the answer**) ends a chat response; any text already received is a partial answer.
Changing a chat's target also ends work on the old target. Use **New conversation**, or
**Reset chat** on the main Chat Assistant page, to begin again.

Collection and collection-document conversations can return in the same browser, but they
are temporary: older conversations expire, browser storage may be unavailable, and signing
out removes them. Search and main Chat Assistant conversations do not survive a reload.
An annotation discussion opened from the reader ends when its dialog closes; discussions
in **Annotations** can be revisited while that workspace remains open, but are not saved
across reloads. Copy important reasoning into your research notes. Chat answers and
summaries are not shared collection records; saved annotations and reviewed proposals are.

Open the allowance indicator (**AI left**) in the header to see the remaining daily allowance and its reset time.
AI operations use this allowance; ordinary search and browsing do not. It measures usage,
not a bill. A stopped or unsuccessful operation may still have used some allowance, and an
operation can be refused when the remainder is too small for it. Continue working manually
or try again after the displayed reset.

On **Chat Assistant**, use the thumbs-up or thumbs-down controls to report whether an
answer helped. For a problem, identify the claim or citation and explain what you expected;
this feedback helps improve the assistant.
