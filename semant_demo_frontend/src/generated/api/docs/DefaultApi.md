# DefaultApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**addAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesPost**](DefaultApi.md#addattributevalueapiusercollectionscollectionidattributesattributeidvaluespost) | **POST** /api/user_collections/{collection_id}/attributes/{attribute_id}/values | Add Attribute Value |
| [**addChunkToCollectionApiUserCollectionsCollectionIdChunksChunkIdPost**](DefaultApi.md#addchunktocollectionapiusercollectionscollectionidchunkschunkidpost) | **POST** /api/user_collections/{collection_id}/chunks/{chunk_id} | Add Chunk To Collection |
| [**addDocumentToCollectionApiUserCollectionsCollectionIdDocumentsDocumentIdPost**](DefaultApi.md#adddocumenttocollectionapiusercollectionscollectioniddocumentsdocumentidpost) | **POST** /api/user_collections/{collection_id}/documents/{document_id} | Add Document To Collection |
| [**assignAttributeValuesApiUserCollectionsCollectionIdAnnotationsAttributesAssignPost**](DefaultApi.md#assignattributevaluesapiusercollectionscollectionidannotationsattributesassignpost) | **POST** /api/user_collections/{collection_id}/annotations/attributes/assign | Assign Attribute Values |
| [**browseDocumentsApiDocumentsBrowseGet**](DefaultApi.md#browsedocumentsapidocumentsbrowseget) | **GET** /api/documents/browse | Browse Documents |
| [**bulkUpdateTagSpansApiTagSpansBulkUpdatePost**](DefaultApi.md#bulkupdatetagspansapitagspansbulkupdatepost) | **POST** /api/tag_spans/bulk_update | Bulk Update Tag Spans |
| [**chatAboutCollectionApiUserCollectionsCollectionIdChatPost**](DefaultApi.md#chataboutcollectionapiusercollectionscollectionidchatpost) | **POST** /api/user_collections/{collection_id}/chat | Chat About Collection |
| [**chatAboutDocumentApiUserCollectionsCollectionIdDocumentsDocumentIdChatPost**](DefaultApi.md#chataboutdocumentapiusercollectionscollectioniddocumentsdocumentidchatpost) | **POST** /api/user_collections/{collection_id}/documents/{document_id}/chat | Chat About Document |
| [**chatAboutPublicDocumentApiDocumentsDocumentIdChatPost**](DefaultApi.md#chataboutpublicdocumentapidocumentsdocumentidchatpost) | **POST** /api/documents/{document_id}/chat | Chat About Public Document |
| [**chatAboutSearchResultsApiSearchChatPost**](DefaultApi.md#chataboutsearchresultsapisearchchatpost) | **POST** /api/search/chat | Chat About Search Results |
| [**checkAnnotationsApiAiCheckAnnotationsPost**](DefaultApi.md#checkannotationsapiaicheckannotationspost) | **POST** /api/ai/check_annotations | Check Annotations |
| [**collectionPassagesApiAnalyticsCollectionPassagesPost**](DefaultApi.md#collectionpassagesapianalyticscollectionpassagespost) | **POST** /api/analytics/collection/passages | Collection Passages |
| [**compareCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsComparePost**](DefaultApi.md#comparecollectionannotationsapiusercollectionscollectionidannotationscomparepost) | **POST** /api/user_collections/{collection_id}/annotations/compare | Compare Collection Annotations |
| [**comparisonAnnotationIdsApiUserCollectionsCollectionIdAnnotationsCompareIdsPost**](DefaultApi.md#comparisonannotationidsapiusercollectionscollectionidannotationscompareidspost) | **POST** /api/user_collections/{collection_id}/annotations/compare/ids | Comparison Annotation Ids |
| [**corpusDistributionsApiAnalyticsCorpusDistributionsPost**](DefaultApi.md#corpusdistributionsapianalyticscorpusdistributionspost) | **POST** /api/analytics/corpus/distributions | Corpus Distributions |
| [**corpusLibraryYearsApiAnalyticsCorpusLibraryYearsPost**](DefaultApi.md#corpuslibraryyearsapianalyticscorpuslibraryyearspost) | **POST** /api/analytics/corpus/library-years | Corpus Library Years |
| [**corpusOverviewApiAnalyticsCorpusOverviewGet**](DefaultApi.md#corpusoverviewapianalyticscorpusoverviewget) | **GET** /api/analytics/corpus/overview | Corpus Overview |
| [**countCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsCountsGet**](DefaultApi.md#countcollectionannotationsapiusercollectionscollectionidannotationscountsget) | **GET** /api/user_collections/{collection_id}/annotations/counts | Count Collection Annotations |
| [**countDocumentChunksApiDocumentsDocumentIdChunksCountGet**](DefaultApi.md#countdocumentchunksapidocumentsdocumentidchunkscountget) | **GET** /api/documents/{document_id}/chunks/count | Count Document Chunks |
| [**createAttributeApiUserCollectionsCollectionIdAttributesPost**](DefaultApi.md#createattributeapiusercollectionscollectionidattributespost) | **POST** /api/user_collections/{collection_id}/attributes | Create Attribute |
| [**createSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsPost**](DefaultApi.md#createsavedselectionapiusercollectionscollectionidsavedselectionspost) | **POST** /api/user_collections/{collection_id}/saved-selections | Create Saved Selection |
| [**createTagApiTagsPost**](DefaultApi.md#createtagapitagspost) | **POST** /api/tags | Create Tag |
| [**createTagSpanApiTagSpansPost**](DefaultApi.md#createtagspanapitagspanspost) | **POST** /api/tag_spans | Create Tag Span |
| [**createUserCollectionApiUserCollectionsPost**](DefaultApi.md#createusercollectionapiusercollectionspost) | **POST** /api/user_collections | Create User Collection |
| [**crosstabCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsCrosstabPost**](DefaultApi.md#crosstabcollectionannotationsapiusercollectionscollectionidannotationscrosstabpost) | **POST** /api/user_collections/{collection_id}/annotations/crosstab | Crosstab Collection Annotations |
| [**deleteAttributeApiUserCollectionsCollectionIdAttributesAttributeIdDelete**](DefaultApi.md#deleteattributeapiusercollectionscollectionidattributesattributeiddelete) | **DELETE** /api/user_collections/{collection_id}/attributes/{attribute_id} | Delete Attribute |
| [**deleteAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesValueIdDelete**](DefaultApi.md#deleteattributevalueapiusercollectionscollectionidattributesattributeidvaluesvalueiddelete) | **DELETE** /api/user_collections/{collection_id}/attributes/{attribute_id}/values/{value_id} | Delete Attribute Value |
| [**deleteAutoSpansApiAiAutoSpansDeletePost**](DefaultApi.md#deleteautospansapiaiautospansdeletepost) | **POST** /api/ai/auto_spans/delete | Delete Auto Spans |
| [**deleteCollectionApiUserCollectionsCollectionIdDelete**](DefaultApi.md#deletecollectionapiusercollectionscollectioniddelete) | **DELETE** /api/user_collections/{collection_id} | Delete Collection |
| [**deleteSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsSelectionIdDelete**](DefaultApi.md#deletesavedselectionapiusercollectionscollectionidsavedselectionsselectioniddelete) | **DELETE** /api/user_collections/{collection_id}/saved-selections/{selection_id} | Delete Saved Selection |
| [**deleteSpansForTagsInDocumentApiTagSpansInDocumentDeletePost**](DefaultApi.md#deletespansfortagsindocumentapitagspansindocumentdeletepost) | **POST** /api/tag_spans/in_document/delete | Delete Spans For Tags In Document |
| [**deleteTagApiTagsTagUuidDelete**](DefaultApi.md#deletetagapitagstaguuiddelete) | **DELETE** /api/tags/{tag_uuid} | Delete Tag |
| [**deleteTagSpanApiTagSpansSpanIdDelete**](DefaultApi.md#deletetagspanapitagspansspaniddelete) | **DELETE** /api/tag_spans/{span_id} | Delete Tag Span |
| [**discussAnnotationsApiAiDiscussAnnotationsPost**](DefaultApi.md#discussannotationsapiaidiscussannotationspost) | **POST** /api/ai/discuss_annotations | Discuss Annotations |
| [**discussSpanApiAiDiscussSpanPost**](DefaultApi.md#discussspanapiaidiscussspanpost) | **POST** /api/ai/discuss_span | Discuss Span |
| [**documentMentionsApiDocumentsDocumentIdMentionsGet**](DefaultApi.md#documentmentionsapidocumentsdocumentidmentionsget) | **GET** /api/documents/{document_id}/mentions | Document Mentions |
| [**downloadCollectionExportApiExportsCollectionsTokenGet**](DefaultApi.md#downloadcollectionexportapiexportscollectionstokenget) | **GET** /api/exports/collections/{token} | Download Collection Export |
| [**entityMentionsApiEntitiesEntityIdMentionsGet**](DefaultApi.md#entitymentionsapientitiesentityidmentionsget) | **GET** /api/entities/{entity_id}/mentions | Entity Mentions |
| [**explainSelectionApiRagExplainPost**](DefaultApi.md#explainselectionapiragexplainpost) | **POST** /api/rag/explain | Explain Selection |
| [**exportCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsExportPost**](DefaultApi.md#exportcollectionannotationsapiusercollectionscollectionidannotationsexportpost) | **POST** /api/user_collections/{collection_id}/annotations/export | Export Collection Annotations |
| [**facetCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsFacetsPost**](DefaultApi.md#facetcollectionannotationsapiusercollectionscollectionidannotationsfacetspost) | **POST** /api/user_collections/{collection_id}/annotations/facets | Facet Collection Annotations |
| [**fetchCollectionApiUserCollectionsCollectionIdGet**](DefaultApi.md#fetchcollectionapiusercollectionscollectionidget) | **GET** /api/user_collections/{collection_id} | Fetch Collection |
| [**fetchCollectionDocumentApiUserCollectionsCollectionIdDocumentsDocumentIdGet**](DefaultApi.md#fetchcollectiondocumentapiusercollectionscollectioniddocumentsdocumentidget) | **GET** /api/user_collections/{collection_id}/documents/{document_id} | Fetch Collection Document |
| [**fetchCollectionsApiUserCollectionsGet**](DefaultApi.md#fetchcollectionsapiusercollectionsget) | **GET** /api/user_collections | Fetch Collections |
| [**fetchDocumentApiDocumentDocumentIdGet**](DefaultApi.md#fetchdocumentapidocumentdocumentidget) | **GET** /api/document/{document_id} | Fetch Document |
| [**getAvailableSearchFiltersApiSearchFiltersGet**](DefaultApi.md#getavailablesearchfiltersapisearchfiltersget) | **GET** /api/search/filters | Get Available Search Filters |
| [**getAvailableSearchVectorsApiSearchVectorsGet**](DefaultApi.md#getavailablesearchvectorsapisearchvectorsget) | **GET** /api/search/vectors | Get Available Search Vectors |
| [**getAvalaibleRagConfigurationsApiRagConfigurationsGet**](DefaultApi.md#getavalaibleragconfigurationsapiragconfigurationsget) | **GET** /api/rag/configurations | Get Avalaible Rag Configurations |
| [**getChunksInRangeApiUserCollectionsCollectionIdDocumentsDocumentIdChunksRangeGet**](DefaultApi.md#getchunksinrangeapiusercollectionscollectioniddocumentsdocumentidchunksrangeget) | **GET** /api/user_collections/{collection_id}/documents/{document_id}/chunks/range | Get Chunks In Range |
| [**getCollectionDocumentChunksApiUserCollectionsCollectionIdDocumentsDocumentIdChunksGet**](DefaultApi.md#getcollectiondocumentchunksapiusercollectionscollectioniddocumentsdocumentidchunksget) | **GET** /api/user_collections/{collection_id}/documents/{document_id}/chunks | Get Collection Document Chunks |
| [**getCollectionDocumentsApiUserCollectionsCollectionIdDocumentsGet**](DefaultApi.md#getcollectiondocumentsapiusercollectionscollectioniddocumentsget) | **GET** /api/user_collections/{collection_id}/documents | Get Collection Documents |
| [**getCollectionMembersApiUserCollectionsCollectionIdMembersGet**](DefaultApi.md#getcollectionmembersapiusercollectionscollectionidmembersget) | **GET** /api/user_collections/{collection_id}/members | Get Collection Members |
| [**getCollectionPeopleApiUserCollectionsCollectionIdPeopleGet**](DefaultApi.md#getcollectionpeopleapiusercollectionscollectionidpeopleget) | **GET** /api/user_collections/{collection_id}/people | Get Collection People |
| [**getCollectionStatsApiUserCollectionsCollectionIdStatsGet**](DefaultApi.md#getcollectionstatsapiusercollectionscollectionidstatsget) | **GET** /api/user_collections/{collection_id}/stats | Get Collection Stats |
| [**getCollectionTagsApiUserCollectionsCollectionIdTagsGet**](DefaultApi.md#getcollectiontagsapiusercollectionscollectionidtagsget) | **GET** /api/user_collections/{collection_id}/tags | Get Collection Tags |
| [**getDocumentStatsApiUserCollectionsCollectionIdDocumentsDocumentIdStatsGet**](DefaultApi.md#getdocumentstatsapiusercollectionscollectioniddocumentsdocumentidstatsget) | **GET** /api/user_collections/{collection_id}/documents/{document_id}/stats | Get Document Stats |
| [**getNeighbourChunkApiUserCollectionsCollectionIdDocumentsDocumentIdChunksNeighbourGet**](DefaultApi.md#getneighbourchunkapiusercollectionscollectioniddocumentsdocumentidchunksneighbourget) | **GET** /api/user_collections/{collection_id}/documents/{document_id}/chunks/neighbour | Get Neighbour Chunk |
| [**getQuotaStatusApiQuotaGet**](DefaultApi.md#getquotastatusapiquotaget) | **GET** /api/quota | Get Quota Status |
| [**getTagApiTagsTagUuidGet**](DefaultApi.md#gettagapitagstaguuidget) | **GET** /api/tags/{tag_uuid} | Get Tag |
| [**getTopicerConfigsApiAiTopicerConfigsGet**](DefaultApi.md#gettopicerconfigsapiaitopicerconfigsget) | **GET** /api/ai/topicer_configs | Get Topicer Configs |
| [**healthHealthGet**](DefaultApi.md#healthhealthget) | **GET** /health | Health |
| [**listAnnotatedDocumentsApiUserCollectionsCollectionIdAnnotationsDocumentsGet**](DefaultApi.md#listannotateddocumentsapiusercollectionscollectionidannotationsdocumentsget) | **GET** /api/user_collections/{collection_id}/annotations/documents | List Annotated Documents |
| [**listAttributeChangesApiUserCollectionsCollectionIdAnnotationsAnnotationIdAttributeChangesGet**](DefaultApi.md#listattributechangesapiusercollectionscollectionidannotationsannotationidattributechangesget) | **GET** /api/user_collections/{collection_id}/annotations/{annotation_id}/attribute-changes | List Attribute Changes |
| [**listAttributesApiUserCollectionsCollectionIdAttributesGet**](DefaultApi.md#listattributesapiusercollectionscollectionidattributesget) | **GET** /api/user_collections/{collection_id}/attributes | List Attributes |
| [**listCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsGet**](DefaultApi.md#listcollectionannotationsapiusercollectionscollectionidannotationsget) | **GET** /api/user_collections/{collection_id}/annotations | List Collection Annotations |
| [**listEntitiesApiEntitiesGet**](DefaultApi.md#listentitiesapientitiesget) | **GET** /api/entities | List Entities |
| [**listFixedSelectionAnnotationsApiUserCollectionsCollectionIdSavedSelectionsSelectionIdAnnotationsGet**](DefaultApi.md#listfixedselectionannotationsapiusercollectionscollectionidsavedselectionsselectionidannotationsget) | **GET** /api/user_collections/{collection_id}/saved-selections/{selection_id}/annotations | List Fixed Selection Annotations |
| [**listFixedSelectionMembersApiUserCollectionsCollectionIdSavedSelectionsSelectionIdMembersGet**](DefaultApi.md#listfixedselectionmembersapiusercollectionscollectionidsavedselectionsselectionidmembersget) | **GET** /api/user_collections/{collection_id}/saved-selections/{selection_id}/members | List Fixed Selection Members |
| [**listSavedSelectionsApiUserCollectionsCollectionIdSavedSelectionsGet**](DefaultApi.md#listsavedselectionsapiusercollectionscollectionidsavedselectionsget) | **GET** /api/user_collections/{collection_id}/saved-selections | List Saved Selections |
| [**listSuggestionRunsApiAiSuggestionRunsGet**](DefaultApi.md#listsuggestionrunsapiaisuggestionrunsget) | **GET** /api/ai/suggestion_runs | List Suggestion Runs |
| [**planAnnotationCheckApiAiCheckAnnotationsPlanPost**](DefaultApi.md#planannotationcheckapiaicheckannotationsplanpost) | **POST** /api/ai/check_annotations/plan | Plan Annotation Check |
| [**queryCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsQueryPost**](DefaultApi.md#querycollectionannotationsapiusercollectionscollectionidannotationsquerypost) | **POST** /api/user_collections/{collection_id}/annotations/query | Query Collection Annotations |
| [**questionApiQuestionPost**](DefaultApi.md#questionapiquestionpost) | **POST** /api/question | Question |
| [**ragChatApiRagChatPost**](DefaultApi.md#ragchatapiragchatpost) | **POST** /api/rag/chat | Rag Chat |
| [**rankedResultsDistributionsApiAnalyticsResultsDistributionsPost**](DefaultApi.md#rankedresultsdistributionsapianalyticsresultsdistributionspost) | **POST** /api/analytics/results/distributions | Ranked Results Distributions |
| [**readDocumentAdjacentChunksApiDocumentsDocumentIdChunksChunkIdAdjacentGet**](DefaultApi.md#readdocumentadjacentchunksapidocumentsdocumentidchunkschunkidadjacentget) | **GET** /api/documents/{document_id}/chunks/{chunk_id}/adjacent | Read Document Adjacent Chunks |
| [**readDocumentChunkWindowApiDocumentsDocumentIdChunksChunkIdWindowGet**](DefaultApi.md#readdocumentchunkwindowapidocumentsdocumentidchunkschunkidwindowget) | **GET** /api/documents/{document_id}/chunks/{chunk_id}/window | Read Document Chunk Window |
| [**readDocumentPageAssetApiDocumentsDocumentIdPagesPageIdKindGet**](DefaultApi.md#readdocumentpageassetapidocumentsdocumentidpagespageidkindget) | **GET** /api/documents/{document_id}/pages/{page_id}/{kind} | Read Document Page Asset |
| [**readDocumentPageChunksApiDocumentsDocumentIdChunksByPageGet**](DefaultApi.md#readdocumentpagechunksapidocumentsdocumentidchunksbypageget) | **GET** /api/documents/{document_id}/chunks/by_page | Read Document Page Chunks |
| [**readDocumentPagesApiDocumentsDocumentIdPagesGet**](DefaultApi.md#readdocumentpagesapidocumentsdocumentidpagesget) | **GET** /api/documents/{document_id}/pages | Read Document Pages |
| [**readDocumentsApiSearchDocumentsReadPost**](DefaultApi.md#readdocumentsapisearchdocumentsreadpost) | **POST** /api/search/documents/read | Read Documents |
| [**readEntityApiEntitiesEntityIdGet**](DefaultApi.md#readentityapientitiesentityidget) | **GET** /api/entities/{entity_id} | Read Entity |
| [**readPassagesApiSearchPassagesReadPost**](DefaultApi.md#readpassagesapisearchpassagesreadpost) | **POST** /api/search/passages/read | Read Passages |
| [**readTagSpansApiTagSpansGet**](DefaultApi.md#readtagspansapitagspansget) | **GET** /api/tag_spans | Read Tag Spans |
| [**readTagSpansBatchApiTagSpansBatchPost**](DefaultApi.md#readtagspansbatchapitagspansbatchpost) | **POST** /api/tag_spans/batch | Read Tag Spans Batch |
| [**removeChunkFromCollectionApiUserCollectionsCollectionIdChunksChunkIdDelete**](DefaultApi.md#removechunkfromcollectionapiusercollectionscollectionidchunkschunkiddelete) | **DELETE** /api/user_collections/{collection_id}/chunks/{chunk_id} | Remove Chunk From Collection |
| [**removeDocumentFromCollectionApiUserCollectionsCollectionIdDocumentsDocumentIdDelete**](DefaultApi.md#removedocumentfromcollectionapiusercollectionscollectioniddocumentsdocumentiddelete) | **DELETE** /api/user_collections/{collection_id}/documents/{document_id} | Remove Document From Collection |
| [**requestCollectionExportApiExportsCollectionsPost**](DefaultApi.md#requestcollectionexportapiexportscollectionspost) | **POST** /api/exports/collections | Request Collection Export |
| [**resolveCollectionAnnotationIdsApiUserCollectionsCollectionIdAnnotationsIdsPost**](DefaultApi.md#resolvecollectionannotationidsapiusercollectionscollectionidannotationsidspost) | **POST** /api/user_collections/{collection_id}/annotations/ids | Resolve Collection Annotation Ids |
| [**restoreCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsRestorePost**](DefaultApi.md#restorecollectionannotationsapiusercollectionscollectionidannotationsrestorepost) | **POST** /api/user_collections/{collection_id}/annotations/restore | Restore Collection Annotations |
| [**reviewCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsReviewPost**](DefaultApi.md#reviewcollectionannotationsapiusercollectionscollectionidannotationsreviewpost) | **POST** /api/user_collections/{collection_id}/annotations/review | Review Collection Annotations |
| [**saveAppFeedbackApiV1FeedbackPost**](DefaultApi.md#saveappfeedbackapiv1feedbackpost) | **POST** /api/v1/feedback | Save App Feedback |
| [**saveFeedbackApiRagFeedbackPost**](DefaultApi.md#savefeedbackapiragfeedbackpost) | **POST** /api/rag/feedback | Save Feedback |
| [**searchApiSearchPost**](DefaultApi.md#searchapisearchpost) | **POST** /api/search | Search |
| [**searchDocumentsApiSearchDocumentsPost**](DefaultApi.md#searchdocumentsapisearchdocumentspost) | **POST** /api/search/documents | Search Documents |
| [**searchPassagesApiSearchPassagesPost**](DefaultApi.md#searchpassagesapisearchpassagespost) | **POST** /api/search/passages | Search Passages |
| [**searchUsersApiUsersSearchGet**](DefaultApi.md#searchusersapiuserssearchget) | **GET** /api/users/search | Search Users |
| [**shareCollectionApiUserCollectionsCollectionIdSharePost**](DefaultApi.md#sharecollectionapiusercollectionscollectionidsharepost) | **POST** /api/user_collections/{collection_id}/share | Share Collection |
| [**suggestSpansOptimizedApiAiSuggestSpansOptimizedPost**](DefaultApi.md#suggestspansoptimizedapiaisuggestspansoptimizedpost) | **POST** /api/ai/suggest_spans/optimized | Suggest Spans Optimized |
| [**suggestSpansSelectionApiAiSuggestSpansSelectionPost**](DefaultApi.md#suggestspansselectionapiaisuggestspansselectionpost) | **POST** /api/ai/suggest_spans/selection | Suggest Spans Selection |
| [**suggestSpansThoroughApiAiSuggestSpansThoroughPost**](DefaultApi.md#suggestspansthoroughapiaisuggestspansthoroughpost) | **POST** /api/ai/suggest_spans/thorough | Suggest Spans Thorough |
| [**textUploadAvailabilityApiTextDocumentsAvailabilityGet**](DefaultApi.md#textuploadavailabilityapitextdocumentsavailabilityget) | **GET** /api/text_documents/availability | Text Upload Availability |
| [**translateApiTranslationPost**](DefaultApi.md#translateapitranslationpost) | **POST** /api/translation | Translate |
| [**ttsCapabilitiesApiTtsCapabilitiesGet**](DefaultApi.md#ttscapabilitiesapittscapabilitiesget) | **GET** /api/tts/capabilities | Tts Capabilities |
| [**ttsLengthApiTtsLengthPost**](DefaultApi.md#ttslengthapittslengthpost) | **POST** /api/tts/length | Tts Length |
| [**ttsSegmentApiTtsSegmentPost**](DefaultApi.md#ttssegmentapittssegmentpost) | **POST** /api/tts/segment | Tts Segment |
| [**ttsTextApiTtsTextPost**](DefaultApi.md#ttstextapittstextpost) | **POST** /api/tts/text | Tts Text |
| [**unshareCollectionApiUserCollectionsCollectionIdShareUserIdDelete**](DefaultApi.md#unsharecollectionapiusercollectionscollectionidshareuseriddelete) | **DELETE** /api/user_collections/{collection_id}/share/{user_id} | Unshare Collection |
| [**updateAttributeApiUserCollectionsCollectionIdAttributesAttributeIdPatch**](DefaultApi.md#updateattributeapiusercollectionscollectionidattributesattributeidpatch) | **PATCH** /api/user_collections/{collection_id}/attributes/{attribute_id} | Update Attribute |
| [**updateAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesValueIdPatch**](DefaultApi.md#updateattributevalueapiusercollectionscollectionidattributesattributeidvaluesvalueidpatch) | **PATCH** /api/user_collections/{collection_id}/attributes/{attribute_id}/values/{value_id} | Update Attribute Value |
| [**updateCollectionApiUserCollectionsCollectionIdPatch**](DefaultApi.md#updatecollectionapiusercollectionscollectionidpatch) | **PATCH** /api/user_collections/{collection_id} | Update Collection |
| [**updateCollectionOwnerApiUserCollectionsCollectionIdOwnerPatch**](DefaultApi.md#updatecollectionownerapiusercollectionscollectionidownerpatch) | **PATCH** /api/user_collections/{collection_id}/owner | Update Collection Owner |
| [**updateSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsSelectionIdPatch**](DefaultApi.md#updatesavedselectionapiusercollectionscollectionidsavedselectionsselectionidpatch) | **PATCH** /api/user_collections/{collection_id}/saved-selections/{selection_id} | Update Saved Selection |
| [**updateTagApiTagsTagUuidPatch**](DefaultApi.md#updatetagapitagstaguuidpatch) | **PATCH** /api/tags/{tag_uuid} | Update Tag |
| [**updateTagSpanApiTagSpansSpanIdPatch**](DefaultApi.md#updatetagspanapitagspansspanidpatch) | **PATCH** /api/tag_spans/{span_id} | Update Tag Span |
| [**uploadTextDocumentsApiUserCollectionsCollectionIdTextDocumentsPost**](DefaultApi.md#uploadtextdocumentsapiusercollectionscollectionidtextdocumentspost) | **POST** /api/user_collections/{collection_id}/text_documents | Upload Text Documents |



## addAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesPost

> Attribute addAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesPost(collectionId, attributeId, postAttributeValue)

Add Attribute Value

Adds a value; returns the attribute.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { AddAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    attributeId: attributeId_example,
    // PostAttributeValue
    postAttributeValue: ...,
  } satisfies AddAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesPostRequest;

  try {
    const data = await api.addAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **attributeId** | `string` |  | [Defaults to `undefined`] |
| **postAttributeValue** | [PostAttributeValue](PostAttributeValue.md) |  | |

### Return type

[**Attribute**](Attribute.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## addChunkToCollectionApiUserCollectionsCollectionIdChunksChunkIdPost

> WriteResult addChunkToCollectionApiUserCollectionsCollectionIdChunksChunkIdPost(collectionId, chunkId)

Add Chunk To Collection

Connects chunk with user collection, and the chunk\&#39;s document with the collection. Owner only. The result reports each link; &#x60;&#x60;outcome&#x60;&#x60; is &#x60;&#x60;partial&#x60;&#x60; when the chunk was linked but its document could not be.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { AddChunkToCollectionApiUserCollectionsCollectionIdChunksChunkIdPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    chunkId: chunkId_example,
  } satisfies AddChunkToCollectionApiUserCollectionsCollectionIdChunksChunkIdPostRequest;

  try {
    const data = await api.addChunkToCollectionApiUserCollectionsCollectionIdChunksChunkIdPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **chunkId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**WriteResult**](WriteResult.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## addDocumentToCollectionApiUserCollectionsCollectionIdDocumentsDocumentIdPost

> WriteResult addDocumentToCollectionApiUserCollectionsCollectionIdDocumentsDocumentIdPost(collectionId, documentId)

Add Document To Collection

Adds document to collection and also links all its chunks to that collection. Owner only. The result lists linked chunks/document and failed links; &#x60;&#x60;outcome&#x60;&#x60; tells whether the document was added completely, partially or not at all.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { AddDocumentToCollectionApiUserCollectionsCollectionIdDocumentsDocumentIdPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    documentId: documentId_example,
  } satisfies AddDocumentToCollectionApiUserCollectionsCollectionIdDocumentsDocumentIdPostRequest;

  try {
    const data = await api.addDocumentToCollectionApiUserCollectionsCollectionIdDocumentsDocumentIdPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **documentId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**WriteResult**](WriteResult.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## assignAttributeValuesApiUserCollectionsCollectionIdAnnotationsAttributesAssignPost

> AttributeAssignResult assignAttributeValuesApiUserCollectionsCollectionIdAnnotationsAttributesAssignPost(collectionId, attributeAssignRequest)

Assign Attribute Values

Adds, removes, replaces or clears (&#x60;&#x60;clear&#x60;&#x60;: every value held, without naming them) the values of one attribute on up to 200 approved annotations (removing and clearing: any annotation), each expected at its &#x60;&#x60;attributeVersion&#x60;&#x60;. Best effort and per item: &#x60;&#x60;succeeded&#x60;&#x60; lists the changed annotations (or those already as asked), &#x60;&#x60;failed&#x60;&#x60; the ones not changed or uncertain, with &#x60;&#x60;edit_conflict&#x60;&#x60; for an annotation whose attributes were written since; &#x60;&#x60;versions&#x60;&#x60; and &#x60;&#x60;values&#x60;&#x60; give the current state. Nothing is rolled back.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { AssignAttributeValuesApiUserCollectionsCollectionIdAnnotationsAttributesAssignPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // AttributeAssignRequest
    attributeAssignRequest: ...,
  } satisfies AssignAttributeValuesApiUserCollectionsCollectionIdAnnotationsAttributesAssignPostRequest;

  try {
    const data = await api.assignAttributeValuesApiUserCollectionsCollectionIdAnnotationsAttributesAssignPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **attributeAssignRequest** | [AttributeAssignRequest](AttributeAssignRequest.md) |  | |

### Return type

[**AttributeAssignResult**](AttributeAssignResult.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## browseDocumentsApiDocumentsBrowseGet

> DocumentBrowse browseDocumentsApiDocumentsBrowseGet(collectionId, limit, offset, sortBy, sortDesc, title, author, publisher, documentType, yearMin, yearMax, titleContains, libraries, languages, chunkLanguages, chunkClassifications)

Browse Documents

Browses the corpus with pagination, filtering and sorting options. With &#x60;&#x60;collection_id&#x60;&#x60; only that collection\&#39;s documents are browsed, which needs read access to it.  &#x60;&#x60;year_min&#x60;&#x60;, &#x60;&#x60;year_max&#x60;&#x60;, &#x60;&#x60;title_contains&#x60;&#x60;, &#x60;&#x60;libraries&#x60;&#x60; and &#x60;&#x60;languages&#x60;&#x60; are the shared document filters (&#x60;&#x60;DocumentFilters&#x60;&#x60;; repeat a list parameter for alternatives): they select the same documents as the Analytics counts for them. &#x60;&#x60;title&#x60;&#x60;, &#x60;&#x60;author&#x60;&#x60;, &#x60;&#x60;publisher&#x60;&#x60; and &#x60;&#x60;document_type&#x60;&#x60; are older substring filters. A filter on a property this corpus database does not record is rejected (422).  &#x60;&#x60;chunk_languages&#x60;&#x60; and &#x60;&#x60;chunk_classifications&#x60;&#x60; are the shared chunk filters (&#x60;&#x60;ChunkFilters&#x60;&#x60;): chunk languages, and &#x60;&#x60;&lt;classification&gt;:&lt;value&gt;&#x60;&#x60; pairs such as &#x60;&#x60;complexity:easy&#x60;&#x60; (repeat a parameter for alternatives). A document matches when, for each filter, some chunk of it has one of the values; different filters may be met by different chunks. They are answered from the documents\&#39; chunk-value summaries, as last recomputed: a document never recomputed matches no chunk filter, and a corpus database without the summaries rejects chunk filters (422). An unconfigured value is rejected (400).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { BrowseDocumentsApiDocumentsBrowseGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string (optional)
    collectionId: collectionId_example,
    // number (optional)
    limit: 56,
    // number (optional)
    offset: 56,
    // string (optional)
    sortBy: sortBy_example,
    // boolean (optional)
    sortDesc: true,
    // string (optional)
    title: title_example,
    // string (optional)
    author: author_example,
    // string (optional)
    publisher: publisher_example,
    // string (optional)
    documentType: documentType_example,
    // number (optional)
    yearMin: 56,
    // number (optional)
    yearMax: 56,
    // Array<string> (optional)
    titleContains: ...,
    // Array<string> (optional)
    libraries: ...,
    // Array<string> (optional)
    languages: ...,
    // Array<string> (optional)
    chunkLanguages: ...,
    // Array<string> (optional)
    chunkClassifications: ...,
  } satisfies BrowseDocumentsApiDocumentsBrowseGetRequest;

  try {
    const data = await api.browseDocumentsApiDocumentsBrowseGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Optional] [Defaults to `undefined`] |
| **limit** | `number` |  | [Optional] [Defaults to `50`] |
| **offset** | `number` |  | [Optional] [Defaults to `0`] |
| **sortBy** | `string` |  | [Optional] [Defaults to `undefined`] |
| **sortDesc** | `boolean` |  | [Optional] [Defaults to `false`] |
| **title** | `string` |  | [Optional] [Defaults to `undefined`] |
| **author** | `string` |  | [Optional] [Defaults to `undefined`] |
| **publisher** | `string` |  | [Optional] [Defaults to `undefined`] |
| **documentType** | `string` |  | [Optional] [Defaults to `undefined`] |
| **yearMin** | `number` |  | [Optional] [Defaults to `undefined`] |
| **yearMax** | `number` |  | [Optional] [Defaults to `undefined`] |
| **titleContains** | `Array<string>` |  | [Optional] |
| **libraries** | `Array<string>` |  | [Optional] |
| **languages** | `Array<string>` |  | [Optional] |
| **chunkLanguages** | `Array<string>` |  | [Optional] |
| **chunkClassifications** | `Array<string>` |  | [Optional] |

### Return type

[**DocumentBrowse**](DocumentBrowse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## bulkUpdateTagSpansApiTagSpansBulkUpdatePost

> BulkUpdateSpansResponse bulkUpdateTagSpansApiTagSpansBulkUpdatePost(bulkUpdateSpansRequest)

Bulk Update Tag Spans

Apply the same :class:&#x60;PatchSpan&#x60; to many spans in one round-trip.  Used by the AI-assist \&quot;Approve / Reject all selected\&quot; action — collapses N PATCH calls into one and lets the server fan them out concurrently.  All spans must belong to &#x60;&#x60;collection_id&#x60;&#x60;, which the user may annotate; otherwise nothing is updated. Updates are best effort: &#x60;&#x60;spans&#x60;&#x60; holds the updated spans and &#x60;&#x60;failed&#x60;&#x60; the spans that could not be updated (&#x60;&#x60;update_span&#x60;&#x60;) and failed best-effort steps of updated spans (derived text or vector). Spans written by someone else since their version in &#x60;&#x60;expected_versions&#x60;&#x60; are not changed (&#x60;&#x60;edit_conflict&#x60;&#x60;; their current state in &#x60;&#x60;conflicts&#x60;&#x60;).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { BulkUpdateTagSpansApiTagSpansBulkUpdatePostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // BulkUpdateSpansRequest
    bulkUpdateSpansRequest: ...,
  } satisfies BulkUpdateTagSpansApiTagSpansBulkUpdatePostRequest;

  try {
    const data = await api.bulkUpdateTagSpansApiTagSpansBulkUpdatePost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **bulkUpdateSpansRequest** | [BulkUpdateSpansRequest](BulkUpdateSpansRequest.md) |  | |

### Return type

[**BulkUpdateSpansResponse**](BulkUpdateSpansResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## chatAboutCollectionApiUserCollectionsCollectionIdChatPost

> chatAboutCollectionApiUserCollectionsCollectionIdChatPost(collectionId, collectionChatRequest)

Chat About Collection

Streams an answer to &#x60;&#x60;question&#x60;&#x60; about the collection (#247), from its passages and facts only: one planning call chooses a search within the collection\&#39;s passages (never other passages of the corpus) and the facts to read: its statistics, its tags with their definitions, a list of its documents with their metadata. The collection\&#39;s members are not given to the model. The client sends the earlier turns and never source text; there is no summary of a collection.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ChatAboutCollectionApiUserCollectionsCollectionIdChatPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // CollectionChatRequest
    collectionChatRequest: ...,
  } satisfies ChatAboutCollectionApiUserCollectionsCollectionIdChatPostRequest;

  try {
    const data = await api.chatAboutCollectionApiUserCollectionsCollectionIdChatPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **collectionChatRequest** | [CollectionChatRequest](CollectionChatRequest.md) |  | |

### Return type

`void` (Empty response body)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **429** | The caller\&#39;s daily AI allowance has no room for the operation; nothing was generated. |  * Retry-After - Seconds until the allowance resets (UTC midnight) <br>  |
| **400** | An unknown search vector or answering configuration (strategy). |  -  |
| **404** | The collection is not readable. |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## chatAboutDocumentApiUserCollectionsCollectionIdDocumentsDocumentIdChatPost

> chatAboutDocumentApiUserCollectionsCollectionIdDocumentsDocumentIdChatPost(collectionId, documentId, documentChatRequest)

Chat About Document

Streams an answer to &#x60;&#x60;question&#x60;&#x60; about the document, from its chunks in the collection only (#248). A short document is sent whole; from a longer one, the passages a planning call chooses for the question (#843). The client sends the earlier turns (&#x60;&#x60;history&#x60;&#x60;) and never source text. &#x60;&#x60;focus&#x60;&#x60;: the user\&#39;s selection or open annotation in the reader, which the answer is given with its surroundings; one that is no longer there is 404, and offsets outside its passage\&#39;s text 400. &#x60;&#x60;summarize&#x60;&#x60;: the document summary instead (#249, #651), of the first &#x60;&#x60;chunk_limit&#x60;&#x60; chunks in the collection.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ChatAboutDocumentApiUserCollectionsCollectionIdDocumentsDocumentIdChatPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    documentId: documentId_example,
    // DocumentChatRequest
    documentChatRequest: ...,
  } satisfies ChatAboutDocumentApiUserCollectionsCollectionIdDocumentsDocumentIdChatPostRequest;

  try {
    const data = await api.chatAboutDocumentApiUserCollectionsCollectionIdDocumentsDocumentIdChatPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **documentId** | `string` |  | [Defaults to `undefined`] |
| **documentChatRequest** | [DocumentChatRequest](DocumentChatRequest.md) |  | |

### Return type

`void` (Empty response body)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **429** | The caller\&#39;s daily AI allowance has no room for the operation; nothing was generated. |  * Retry-After - Seconds until the allowance resets (UTC midnight) <br>  |
| **400** | Offsets outside the selection\&#39;s passage, a document too long to index, or an unknown answering configuration (strategy). |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## chatAboutPublicDocumentApiDocumentsDocumentIdChatPost

> chatAboutPublicDocumentApiDocumentsDocumentIdChatPost(documentId, documentChatRequest)

Chat About Public Document

Streams an answer to &#x60;&#x60;question&#x60;&#x60; about a public document (#1022), from all its chunks: the public document view\&#39;s chat, as the collection document chat does in a collection (same request, events and strategies). A document that is not public is 404, with nothing read and no model called (a restricted one is read only through a collection). Signed-out users may ask under the daily AI allowance. &#x60;&#x60;focus&#x60;&#x60; is only a text selection: annotations belong to collections (400). &#x60;&#x60;summarize&#x60;&#x60;: the document summary of its first &#x60;&#x60;chunk_limit&#x60;&#x60; chunks.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ChatAboutPublicDocumentApiDocumentsDocumentIdChatPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    documentId: documentId_example,
    // DocumentChatRequest
    documentChatRequest: ...,
  } satisfies ChatAboutPublicDocumentApiDocumentsDocumentIdChatPostRequest;

  try {
    const data = await api.chatAboutPublicDocumentApiDocumentsDocumentIdChatPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **documentId** | `string` |  | [Defaults to `undefined`] |
| **documentChatRequest** | [DocumentChatRequest](DocumentChatRequest.md) |  | |

### Return type

`void` (Empty response body)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **429** | The caller\&#39;s daily AI allowance has no room for the operation; nothing was generated. |  * Retry-After - Seconds until the allowance resets (UTC midnight) <br>  |
| **400** | An annotation as the focus, offsets outside the selection\&#39;s passage, a document too long to index, or an unknown answering configuration (strategy). |  -  |
| **404** | The document is not public, or has no passages that can be read. |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## chatAboutSearchResultsApiSearchChatPost

> chatAboutSearchResultsApiSearchChatPost(searchChatRequest)

Chat About Search Results

Streams an answer to &#x60;&#x60;question&#x60;&#x60; about the search results &#x60;&#x60;chunk_ids&#x60;&#x60; only (#245): the search\&#39;s ranking or the user\&#39;s selection of it. They are read again under the search\&#39;s &#x60;&#x60;criteria&#x60;&#x60; and collection, and those the search could not have returned are left out. A few results (&#x60;&#x60;SEARCH_CHAT_WHOLE_MAX_RESULTS&#x60;&#x60;) are sent whole; for more, one planning call chooses a search within them or their best-ranked ones, while streaming (#931). Signed-out users may ask about public results under the daily AI allowance. The client sends the earlier turns and never source text. &#x60;&#x60;summarize&#x60;&#x60;: the results summary of the first &#x60;&#x60;MAX_SEARCH_CHAT_RESULTS&#x60;&#x60; instead (#651).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ChatAboutSearchResultsApiSearchChatPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // SearchChatRequest
    searchChatRequest: ...,
  } satisfies ChatAboutSearchResultsApiSearchChatPostRequest;

  try {
    const data = await api.chatAboutSearchResultsApiSearchChatPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **searchChatRequest** | [SearchChatRequest](SearchChatRequest.md) |  | |

### Return type

`void` (Empty response body)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **429** | The caller\&#39;s daily AI allowance has no room for the operation; nothing was generated. |  * Retry-After - Seconds until the allowance resets (UTC midnight) <br>  |
| **401** | The search is in a user collection and the caller is not signed in. |  -  |
| **400** | More results than a search returns, an unknown search vector, or an unknown answering configuration (strategy). |  -  |
| **404** | None of the search results can be read any more, or the collection is not readable. |  -  |
| **422** | A filter of the criteria is not available in this corpus database. |  -  |
| **413** | The question and the first search result do not fit the input limit. |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## checkAnnotationsApiAiCheckAnnotationsPost

> checkAnnotationsApiAiCheckAnnotationsPost(checkAnnotationsRequest)

Check Annotations

Stream a session-only quality check of a fixed set of the collection\&#39;s annotations (#980) as &#x60;&#x60;AnnotationCheckEvent&#x60;&#x60; NDJSON lines: &#x60;&#x60;start&#x60;&#x60; with the plan and the model\&#39;s configuration, one &#x60;&#x60;batch&#x60;&#x60; per batch with its validated findings (or its error), then &#x60;&#x60;end&#x60;&#x60; with the outcome. Nothing is changed or stored. Access, the set and the plan are checked before the stream; the first batch is admitted against the daily allowance before it (429), each later one right before it is sent.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { CheckAnnotationsApiAiCheckAnnotationsPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // CheckAnnotationsRequest
    checkAnnotationsRequest: ...,
  } satisfies CheckAnnotationsApiAiCheckAnnotationsPostRequest;

  try {
    const data = await api.checkAnnotationsApiAiCheckAnnotationsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **checkAnnotationsRequest** | [CheckAnnotationsRequest](CheckAnnotationsRequest.md) |  | |

### Return type

`void` (Empty response body)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **429** | The caller\&#39;s daily AI allowance has no room for the operation; nothing was generated. |  * Retry-After - Seconds until the allowance resets (UTC midnight) <br>  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## collectionPassagesApiAnalyticsCollectionPassagesPost

> CollectionPassages collectionPassagesApiAnalyticsCollectionPassagesPost(collectionPassagesRequest)

Collection Passages

Counts of the passages included in one user collection (#807; the chunks linked to it, not every passage of its documents), for readers of the collection only (401 without a user, 404 otherwise), always counted now. Without &#x60;&#x60;dimension&#x60;&#x60;: the total and the passages per detected language. With &#x60;&#x60;dimension&#x60;&#x60; (a chunk classification the search filters configure, 400 otherwise): the total and the passages per value of that classification only, every configured value included; a passage can hold several.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { CollectionPassagesApiAnalyticsCollectionPassagesPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // CollectionPassagesRequest
    collectionPassagesRequest: ...,
  } satisfies CollectionPassagesApiAnalyticsCollectionPassagesPostRequest;

  try {
    const data = await api.collectionPassagesApiAnalyticsCollectionPassagesPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionPassagesRequest** | [CollectionPassagesRequest](CollectionPassagesRequest.md) |  | |

### Return type

[**CollectionPassages**](CollectionPassages.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## compareCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsComparePost

> AnnotationComparison compareCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsComparePost(collectionId, annotationComparisonRequest)

Compare Collection Annotations

Two subsets of the collection\&#39;s annotations compared (#821): each a lexical annotation query or a fixed set of annotation ids. How many annotations each holds and how many both (subsets may overlap), and each dimension of &#x60;&#x60;facets&#x60;&#x60; counted in subset &#x60;&#x60;a&#x60;&#x60;, subset &#x60;&#x60;b&#x60;&#x60; and in both. Ranked subsets are refused (400).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { CompareCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsComparePostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // AnnotationComparisonRequest
    annotationComparisonRequest: ...,
  } satisfies CompareCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsComparePostRequest;

  try {
    const data = await api.compareCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsComparePost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **annotationComparisonRequest** | [AnnotationComparisonRequest](AnnotationComparisonRequest.md) |  | |

### Return type

[**AnnotationComparison**](AnnotationComparison.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## comparisonAnnotationIdsApiUserCollectionsCollectionIdAnnotationsCompareIdsPost

> AnnotationIds comparisonAnnotationIdsApiUserCollectionsCollectionIdAnnotationsCompareIdsPost(collectionId, annotationComparisonIdsRequest)

Comparison Annotation Ids

The ids of one part of a comparison (#821): &#x60;&#x60;a&#x60;&#x60;, &#x60;&#x60;b&#x60;&#x60;, &#x60;&#x60;both&#x60;&#x60;, &#x60;&#x60;a_only&#x60;&#x60; or &#x60;&#x60;b_only&#x60;&#x60;, of one value of &#x60;&#x60;facet&#x60;&#x60; when given (no &#x60;&#x60;value&#x60;&#x60;: its Missing line), exactly the annotations counted there. At most 5,000; more is refused (400), never truncated.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ComparisonAnnotationIdsApiUserCollectionsCollectionIdAnnotationsCompareIdsPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // AnnotationComparisonIdsRequest
    annotationComparisonIdsRequest: ...,
  } satisfies ComparisonAnnotationIdsApiUserCollectionsCollectionIdAnnotationsCompareIdsPostRequest;

  try {
    const data = await api.comparisonAnnotationIdsApiUserCollectionsCollectionIdAnnotationsCompareIdsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **annotationComparisonIdsRequest** | [AnnotationComparisonIdsRequest](AnnotationComparisonIdsRequest.md) |  | |

### Return type

[**AnnotationIds**](AnnotationIds.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## corpusDistributionsApiAnalyticsCorpusDistributionsPost

> CorpusDistributions corpusDistributionsApiAnalyticsCorpusDistributionsPost(corpusDistributionsRequest)

Corpus Distributions

Document counts of the searchable corpus (public), or of one user collection\&#39;s documents (&#x60;&#x60;user_collection_id&#x60;&#x60;, #622), restricted by metadata filters and chunk filters: the matching total and the matching documents per publication year, source library and document language. Chunk filters apply per dimension (some chunk of the document has one of the values), as in document browsing. Without filters, a recent result of the searchable corpus may be served again; a collection\&#39;s documents are always counted now, for readers of the collection only (401 without a user, 404 otherwise). A filter on a property this corpus database does not record (including chunk filters without the documents\&#39; chunk-value summaries) is rejected (422), never answered with 0.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { CorpusDistributionsApiAnalyticsCorpusDistributionsPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // CorpusDistributionsRequest
    corpusDistributionsRequest: ...,
  } satisfies CorpusDistributionsApiAnalyticsCorpusDistributionsPostRequest;

  try {
    const data = await api.corpusDistributionsApiAnalyticsCorpusDistributionsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **corpusDistributionsRequest** | [CorpusDistributionsRequest](CorpusDistributionsRequest.md) |  | |

### Return type

[**CorpusDistributions**](CorpusDistributions.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## corpusLibraryYearsApiAnalyticsCorpusLibraryYearsPost

> LibraryYearDistribution corpusLibraryYearsApiAnalyticsCorpusLibraryYearsPost(corpusDistributionsRequest)

Corpus Library Years

Document counts of the searchable corpus (public), or of one user collection\&#39;s documents (&#x60;&#x60;user_collection_id&#x60;&#x60;), restricted by metadata filters, per source library and publication year: one row per library (most documents first) and one for the remaining documents. Computed on request; takes about as long again as the distributions. The collection, its access and the filters are applied and rejected as for the distributions.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { CorpusLibraryYearsApiAnalyticsCorpusLibraryYearsPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // CorpusDistributionsRequest
    corpusDistributionsRequest: ...,
  } satisfies CorpusLibraryYearsApiAnalyticsCorpusLibraryYearsPostRequest;

  try {
    const data = await api.corpusLibraryYearsApiAnalyticsCorpusLibraryYearsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **corpusDistributionsRequest** | [CorpusDistributionsRequest](CorpusDistributionsRequest.md) |  | |

### Return type

[**LibraryYearDistribution**](LibraryYearDistribution.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## corpusOverviewApiAnalyticsCorpusOverviewGet

> CorpusOverview corpusOverviewApiAnalyticsCorpusOverviewGet()

Corpus Overview

Document counts of the searchable corpus (public): the total and the documents by publication decade, source library and document language, with unknown values and unavailable properties stated explicitly. A recent result may be served again (&#x60;&#x60;data_source&#x60;&#x60;, &#x60;&#x60;computed_at&#x60;&#x60;).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { CorpusOverviewApiAnalyticsCorpusOverviewGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const api = new DefaultApi();

  try {
    const data = await api.corpusOverviewApiAnalyticsCorpusOverviewGet();
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters

This endpoint does not need any parameter.

### Return type

[**CorpusOverview**](CorpusOverview.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## countCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsCountsGet

> AnnotationCounts countCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsCountsGet(collectionId, tagId)

Count Collection Annotations

How many approved annotations, unresolved suggestions and rejected suggestions the collection holds (of the given tags), e.g. to warn what a delete would remove along.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { CountCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsCountsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // Array<string> | Only annotations of these tags (repeat the parameter) (optional)
    tagId: ...,
  } satisfies CountCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsCountsGetRequest;

  try {
    const data = await api.countCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsCountsGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **tagId** | `Array<string>` | Only annotations of these tags (repeat the parameter) | [Optional] |

### Return type

[**AnnotationCounts**](AnnotationCounts.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## countDocumentChunksApiDocumentsDocumentIdChunksCountGet

> number countDocumentChunksApiDocumentsDocumentIdChunksCountGet(documentId, collectionId)

Count Document Chunks

Returns the total number of chunks in the given document; 0 for an unknown document and, without &#x60;&#x60;collection_id&#x60;&#x60;, for one that is not public.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { CountDocumentChunksApiDocumentsDocumentIdChunksCountGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    documentId: documentId_example,
    // string | Read the document through this collection: needs read access to it, and the document must belong to it. Without it, only public documents are readable (#279). (optional)
    collectionId: collectionId_example,
  } satisfies CountDocumentChunksApiDocumentsDocumentIdChunksCountGetRequest;

  try {
    const data = await api.countDocumentChunksApiDocumentsDocumentIdChunksCountGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **documentId** | `string` |  | [Defaults to `undefined`] |
| **collectionId** | `string` | Read the document through this collection: needs read access to it, and the document must belong to it. Without it, only public documents are readable (#279). | [Optional] [Defaults to `undefined`] |

### Return type

**number**

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createAttributeApiUserCollectionsCollectionIdAttributesPost

> Attribute createAttributeApiUserCollectionsCollectionIdAttributesPost(collectionId, postAttribute)

Create Attribute

Defines an attribute (with initial values) of the collection. Owner and shared users.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { CreateAttributeApiUserCollectionsCollectionIdAttributesPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // PostAttribute
    postAttribute: ...,
  } satisfies CreateAttributeApiUserCollectionsCollectionIdAttributesPostRequest;

  try {
    const data = await api.createAttributeApiUserCollectionsCollectionIdAttributesPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **postAttribute** | [PostAttribute](PostAttribute.md) |  | |

### Return type

[**Attribute**](Attribute.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsPost

> SavedSelection createSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsPost(collectionId, postSavedSelection)

Create Saved Selection

Saves a live filter (&#x60;&#x60;query&#x60;&#x60;: the annotation query and how it is listed, evaluated again on every open) or a fixed selection (&#x60;&#x60;members&#x60;&#x60;: annotation ids and their versions, listed as they are now on every open; never other annotations).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { CreateSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // PostSavedSelection
    postSavedSelection: ...,
  } satisfies CreateSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsPostRequest;

  try {
    const data = await api.createSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **postSavedSelection** | [PostSavedSelection](PostSavedSelection.md) |  | |

### Return type

[**SavedSelection**](SavedSelection.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createTagApiTagsPost

> Tag createTagApiTagsPost(collectionId, postTag)

Create Tag

Creates a tag in the collection, or returns the existing tag with the same fields. If the tag cannot be added to its collection it is removed again and the request fails (500); creating it again is safe.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { CreateTagApiTagsPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // PostTag
    postTag: ...,
  } satisfies CreateTagApiTagsPostRequest;

  try {
    const data = await api.createTagApiTagsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **postTag** | [PostTag](PostTag.md) |  | |

### Return type

[**Tag**](Tag.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createTagSpanApiTagSpansPost

> TagSpanWriteResult createTagSpanApiTagSpansPost(postSpan)

Create Tag Span

Adds new TagSpan with its derived text and vector. &#x60;&#x60;outcome&#x60;&#x60; is &#x60;&#x60;partial&#x60;&#x60; when the span was saved but its derived data could not be stored. Offsets outside the text of the chunk\&#39;s document are rejected (400).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { CreateTagSpanApiTagSpansPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // PostSpan
    postSpan: ...,
  } satisfies CreateTagSpanApiTagSpansPostRequest;

  try {
    const data = await api.createTagSpanApiTagSpansPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **postSpan** | [PostSpan](PostSpan.md) |  | |

### Return type

[**TagSpanWriteResult**](TagSpanWriteResult.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createUserCollectionApiUserCollectionsPost

> Collection createUserCollectionApiUserCollectionsPost(postCollection)

Create User Collection

Creates user collection in weaviate db, or not if the same user collection already exists

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { CreateUserCollectionApiUserCollectionsPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // PostCollection
    postCollection: ...,
  } satisfies CreateUserCollectionApiUserCollectionsPostRequest;

  try {
    const data = await api.createUserCollectionApiUserCollectionsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **postCollection** | [PostCollection](PostCollection.md) |  | |

### Return type

[**Collection**](Collection.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## crosstabCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsCrosstabPost

> AnnotationCrosstab crosstabCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsCrosstabPost(collectionId, annotationCrosstabRequest)

Crosstab Collection Annotations

The annotations of a lexical annotation query counted by a value of &#x60;&#x60;rows&#x60;&#x60; and of &#x60;&#x60;columns&#x60;&#x60; at once (#820; dimensions as the facets of #667), with a Missing line on both axes. At most &#x60;&#x60;MAX_CROSSTAB_VALUES&#x60;&#x60; values per axis are shown, the others reported as &#x60;&#x60;truncated&#x60;&#x60;. With an attribute among the dimensions the population is the query\&#39;s confirmed annotations of tags it applies to.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { CrosstabCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsCrosstabPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // AnnotationCrosstabRequest
    annotationCrosstabRequest: ...,
  } satisfies CrosstabCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsCrosstabPostRequest;

  try {
    const data = await api.crosstabCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsCrosstabPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **annotationCrosstabRequest** | [AnnotationCrosstabRequest](AnnotationCrosstabRequest.md) |  | |

### Return type

[**AnnotationCrosstab**](AnnotationCrosstab.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteAttributeApiUserCollectionsCollectionIdAttributesAttributeIdDelete

> deleteAttributeApiUserCollectionsCollectionIdAttributesAttributeIdDelete(collectionId, attributeId)

Delete Attribute

Deletes an attribute no annotation has a value of; otherwise 409 with the number affected.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { DeleteAttributeApiUserCollectionsCollectionIdAttributesAttributeIdDeleteRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    attributeId: attributeId_example,
  } satisfies DeleteAttributeApiUserCollectionsCollectionIdAttributesAttributeIdDeleteRequest;

  try {
    const data = await api.deleteAttributeApiUserCollectionsCollectionIdAttributesAttributeIdDelete(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **attributeId** | `string` |  | [Defaults to `undefined`] |

### Return type

`void` (Empty response body)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesValueIdDelete

> Attribute deleteAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesValueIdDelete(collectionId, attributeId, valueId)

Delete Attribute Value

Deletes a value no annotation has; otherwise 409 with the number affected. Returns the attribute.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { DeleteAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesValueIdDeleteRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    attributeId: attributeId_example,
    // string
    valueId: valueId_example,
  } satisfies DeleteAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesValueIdDeleteRequest;

  try {
    const data = await api.deleteAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesValueIdDelete(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **attributeId** | `string` |  | [Defaults to `undefined`] |
| **valueId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**Attribute**](Attribute.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteAutoSpansApiAiAutoSpansDeletePost

> DeleteAutoSpansResponse deleteAutoSpansApiAiAutoSpansDeletePost(deleteAutoSpansRequest)

Delete Auto Spans

Delete unresolved AI spans by tag (legacy cleanup) or explicitly selected ids.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { DeleteAutoSpansApiAiAutoSpansDeletePostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // DeleteAutoSpansRequest
    deleteAutoSpansRequest: ...,
  } satisfies DeleteAutoSpansApiAiAutoSpansDeletePostRequest;

  try {
    const data = await api.deleteAutoSpansApiAiAutoSpansDeletePost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **deleteAutoSpansRequest** | [DeleteAutoSpansRequest](DeleteAutoSpansRequest.md) |  | |

### Return type

[**DeleteAutoSpansResponse**](DeleteAutoSpansResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteCollectionApiUserCollectionsCollectionIdDelete

> deleteCollectionApiUserCollectionsCollectionIdDelete(collectionId)

Delete Collection

Deletes a collection with its tags, annotations, attribute definitions and saved selections. Owner only. If a step fails, the request fails (500) with the completed steps in the body; completed deletions are kept and deleting again continues.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { DeleteCollectionApiUserCollectionsCollectionIdDeleteRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
  } satisfies DeleteCollectionApiUserCollectionsCollectionIdDeleteRequest;

  try {
    const data = await api.deleteCollectionApiUserCollectionsCollectionIdDelete(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |

### Return type

`void` (Empty response body)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsSelectionIdDelete

> deleteSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsSelectionIdDelete(collectionId, selectionId)

Delete Saved Selection

Deletes a saved selection. Its creator and the collection owner.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { DeleteSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsSelectionIdDeleteRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    selectionId: selectionId_example,
  } satisfies DeleteSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsSelectionIdDeleteRequest;

  try {
    const data = await api.deleteSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsSelectionIdDelete(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **selectionId** | `string` |  | [Defaults to `undefined`] |

### Return type

`void` (Empty response body)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteSpansForTagsInDocumentApiTagSpansInDocumentDeletePost

> DeleteSpansForTagsResponse deleteSpansForTagsInDocumentApiTagSpansInDocumentDeletePost(deleteSpansForTagsRequest)

Delete Spans For Tags In Document

Bulk-delete approved (&#x60;&#x60;type &#x3D;&#x3D; \&#39;pos\&#39;&#x60;&#x60;) spans for the given tag ids within a single (collection, document) scope. Negatives and unresolved auto suggestions are left untouched.  Best effort: &#x60;&#x60;succeeded&#x60;&#x60; lists the deleted spans and &#x60;&#x60;failed&#x60;&#x60; those that could not be deleted (&#x60;&#x60;delete_span&#x60;&#x60;).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { DeleteSpansForTagsInDocumentApiTagSpansInDocumentDeletePostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // DeleteSpansForTagsRequest
    deleteSpansForTagsRequest: ...,
  } satisfies DeleteSpansForTagsInDocumentApiTagSpansInDocumentDeletePostRequest;

  try {
    const data = await api.deleteSpansForTagsInDocumentApiTagSpansInDocumentDeletePost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **deleteSpansForTagsRequest** | [DeleteSpansForTagsRequest](DeleteSpansForTagsRequest.md) |  | |

### Return type

[**DeleteSpansForTagsResponse**](DeleteSpansForTagsResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteTagApiTagsTagUuidDelete

> deleteTagApiTagsTagUuidDelete(tagUuid)

Delete Tag

Deletes the tag with its annotations, then removes it from the collection attributes that list it (an attribute that loses its last tag applies to no tag, never to all tags). If a step fails, the request fails (500) with the completed steps in the body; completed deletions are kept and deleting again continues. When only the last step (&#x60;&#x60;remove_from_attributes&#x60;&#x60;) fails, the tag is deleted and stays listed on those attributes.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { DeleteTagApiTagsTagUuidDeleteRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    tagUuid: tagUuid_example,
  } satisfies DeleteTagApiTagsTagUuidDeleteRequest;

  try {
    const data = await api.deleteTagApiTagsTagUuidDelete(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **tagUuid** | `string` |  | [Defaults to `undefined`] |

### Return type

`void` (Empty response body)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteTagSpanApiTagSpansSpanIdDelete

> WriteResult deleteTagSpanApiTagSpansSpanIdDelete(spanId, collectionId, expectedVersion)

Delete Tag Span

Delete a TagSpan. A span written by someone else since &#x60;&#x60;expected_version&#x60;&#x60; is not deleted (409).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { DeleteTagSpanApiTagSpansSpanIdDeleteRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    spanId: spanId_example,
    // string | Collection of the span; a span of another collection is not found
    collectionId: collectionId_example,
    // number | The span\'s editVersion as the client knows it: when someone else wrote the span since, nothing is changed and the answer is 409 with the current span (``current``) (optional)
    expectedVersion: 56,
  } satisfies DeleteTagSpanApiTagSpansSpanIdDeleteRequest;

  try {
    const data = await api.deleteTagSpanApiTagSpansSpanIdDelete(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **spanId** | `string` |  | [Defaults to `undefined`] |
| **collectionId** | `string` | Collection of the span; a span of another collection is not found | [Defaults to `undefined`] |
| **expectedVersion** | `number` | The span\&#39;s editVersion as the client knows it: when someone else wrote the span since, nothing is changed and the answer is 409 with the current span (&#x60;&#x60;current&#x60;&#x60;) | [Optional] [Defaults to `undefined`] |

### Return type

[**WriteResult**](WriteResult.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## discussAnnotationsApiAiDiscussAnnotationsPost

> discussAnnotationsApiAiDiscussAnnotationsPost(discussAnnotationsRequest)

Discuss Annotations

Stream an assistant reply about a fixed set of the collection\&#39;s annotations (#978) as &#x60;&#x60;AnnotationChatEvent&#x60;&#x60; NDJSON lines: first the coverage of the set and the labels the reply may cite, then text deltas, the validated citations and &#x60;&#x60;done&#x60;&#x60;.  The set\&#39;s annotations are read and checked (collection access, membership, source still in the collection) before the stream starts; ids that cannot be read are counted, never replaced.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { DiscussAnnotationsApiAiDiscussAnnotationsPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // DiscussAnnotationsRequest
    discussAnnotationsRequest: ...,
  } satisfies DiscussAnnotationsApiAiDiscussAnnotationsPostRequest;

  try {
    const data = await api.discussAnnotationsApiAiDiscussAnnotationsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **discussAnnotationsRequest** | [DiscussAnnotationsRequest](DiscussAnnotationsRequest.md) |  | |

### Return type

`void` (Empty response body)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **429** | The caller\&#39;s daily AI allowance has no room for the operation; nothing was generated. |  * Retry-After - Seconds until the allowance resets (UTC midnight) <br>  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## discussSpanApiAiDiscussSpanPost

> discussSpanApiAiDiscussSpanPost(discussSpanRequest)

Discuss Span

Stream an assistant reply discussing whether the given span fits its tag.  The request body carries the full chat history; the backend resolves span / document / tag context and prepends it as a system message before streaming the reply from the span_chat feature\&#39;s model tier.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { DiscussSpanApiAiDiscussSpanPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // DiscussSpanRequest
    discussSpanRequest: ...,
  } satisfies DiscussSpanApiAiDiscussSpanPostRequest;

  try {
    const data = await api.discussSpanApiAiDiscussSpanPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **discussSpanRequest** | [DiscussSpanRequest](DiscussSpanRequest.md) |  | |

### Return type

`void` (Empty response body)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **429** | The caller\&#39;s daily AI allowance has no room for the operation; nothing was generated. |  * Retry-After - Seconds until the allowance resets (UTC midnight) <br>  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## documentMentionsApiDocumentsDocumentIdMentionsGet

> MentionPage documentMentionsApiDocumentsDocumentIdMentionsGet(documentId, limit, offset)

Document Mentions

The mentions of one public document by position, linked or not, for the reader. 404 for a document that is not public or does not exist.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { DocumentMentionsApiDocumentsDocumentIdMentionsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const api = new DefaultApi();

  const body = {
    // string
    documentId: documentId_example,
    // number (optional)
    limit: 56,
    // number (optional)
    offset: 56,
  } satisfies DocumentMentionsApiDocumentsDocumentIdMentionsGetRequest;

  try {
    const data = await api.documentMentionsApiDocumentsDocumentIdMentionsGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **documentId** | `string` |  | [Defaults to `undefined`] |
| **limit** | `number` |  | [Optional] [Defaults to `500`] |
| **offset** | `number` |  | [Optional] [Defaults to `0`] |

### Return type

[**MentionPage**](MentionPage.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## downloadCollectionExportApiExportsCollectionsTokenGet

> downloadCollectionExportApiExportsCollectionsTokenGet(token)

Download Collection Export

Downloads the export a ticket from &#x60;&#x60;POST /api/exports/collections&#x60;&#x60; names (no sign-in header: the path is the credential, valid once). Access is checked again; 404 for an unknown, used or expired path or a collection no longer readable.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { DownloadCollectionExportApiExportsCollectionsTokenGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const api = new DefaultApi();

  const body = {
    // string
    token: token_example,
  } satisfies DownloadCollectionExportApiExportsCollectionsTokenGetRequest;

  try {
    const data = await api.downloadCollectionExportApiExportsCollectionsTokenGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **token** | `string` |  | [Defaults to `undefined`] |

### Return type

`void` (Empty response body)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/zip`, `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | The export as a ZIP of JSON files. |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## entityMentionsApiEntitiesEntityIdMentionsGet

> MentionPage entityMentionsApiEntitiesEntityIdMentionsGet(entityId, order, limit, offset)

Entity Mentions

The identity\&#39;s mentions in public documents with their document, date and context, by the document\&#39;s year; empty when there are none. 404 for an unknown identity.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { EntityMentionsApiEntitiesEntityIdMentionsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const api = new DefaultApi();

  const body = {
    // string
    entityId: entityId_example,
    // 'year_asc' | 'year_desc' (optional)
    order: order_example,
    // number (optional)
    limit: 56,
    // number (optional)
    offset: 56,
  } satisfies EntityMentionsApiEntitiesEntityIdMentionsGetRequest;

  try {
    const data = await api.entityMentionsApiEntitiesEntityIdMentionsGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **entityId** | `string` |  | [Defaults to `undefined`] |
| **order** | `year_asc`, `year_desc` |  | [Optional] [Defaults to `&#39;year_asc&#39;`] [Enum: year_asc, year_desc] |
| **limit** | `number` |  | [Optional] [Defaults to `50`] |
| **offset** | `number` |  | [Optional] [Defaults to `0`] |

### Return type

[**MentionPage**](MentionPage.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## explainSelectionApiRagExplainPost

> Explanation explainSelectionApiRagExplainPost(explainSelectionRequest)

Explain Selection

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ExplainSelectionApiRagExplainPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // ExplainSelectionRequest
    explainSelectionRequest: ...,
  } satisfies ExplainSelectionApiRagExplainPostRequest;

  try {
    const data = await api.explainSelectionApiRagExplainPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **explainSelectionRequest** | [ExplainSelectionRequest](ExplainSelectionRequest.md) |  | |

### Return type

[**Explanation**](Explanation.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **429** | The caller\&#39;s daily AI allowance has no room for the operation; nothing was generated. |  * Retry-After - Seconds until the allowance resets (UTC midnight) <br>  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## exportCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsExportPost

> string exportCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsExportPost(collectionId, annotationExportRequest)

Export Collection Annotations

A CSV file of the collection\&#39;s annotations (#719): the selected ones (&#x60;&#x60;selection&#x60;&#x60;, every status, whatever the filters), every match of the annotation query (&#x60;&#x60;filters&#x60;&#x60;) or every annotation of the chosen statuses (&#x60;&#x60;collection&#x60;&#x60;), in no particular order. The annotations are resolved by id before the first row: &#x60;&#x60;X-Export-Count&#x60;&#x60; is the number of rows, one created later is not exported, &#x60;&#x60;X-Export-Missing&#x60;&#x60; the selected ids that are no annotation of the collection. A scope that cannot be resolved completely is refused (400) before any row; when a resolved annotation is deleted or a read fails during the export the download is aborted, never ended early as a shorter file. Collection read access.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ExportCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsExportPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // AnnotationExportRequest
    annotationExportRequest: ...,
  } satisfies ExportCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsExportPostRequest;

  try {
    const data = await api.exportCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsExportPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **annotationExportRequest** | [AnnotationExportRequest](AnnotationExportRequest.md) |  | |

### Return type

**string**

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `text/csv`, `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | UTF-8 CSV with a byte order mark, one row per annotation, or (format json) one JSON document: manifest, annotations, completion |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## facetCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsFacetsPost

> AnnotationFacets facetCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsFacetsPost(collectionId, annotationFacetsRequest)

Facet Collection Annotations

How many annotations each choice of the facets &#x60;&#x60;tag&#x60;&#x60;, &#x60;&#x60;type&#x60;&#x60;, &#x60;&#x60;document&#x60;&#x60;, &#x60;&#x60;year&#x60;&#x60;, &#x60;&#x60;library&#x60;&#x60;, &#x60;&#x60;language&#x60;&#x60; and &#x60;&#x60;attribute:&lt;id&gt;&#x60;&#x60; would give for the annotation query (#667), with the annotations without a value (&#x60;&#x60;missing&#x60;&#x60;). Lexical queries are counted over every match, each facet with its own filter removed (&#x60;&#x60;population&#x60;&#x60; &#x60;&#x60;filtered&#x60;&#x60;); a ranked &#x60;&#x60;ranking&#x60;&#x60; over exactly its top &#x60;&#x60;k&#x60;&#x60; (&#x60;&#x60;top_k&#x60;&#x60;). Attribute facets on a store without attribute properties answer 503.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { FacetCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsFacetsPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // AnnotationFacetsRequest
    annotationFacetsRequest: ...,
  } satisfies FacetCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsFacetsPostRequest;

  try {
    const data = await api.facetCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsFacetsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **annotationFacetsRequest** | [AnnotationFacetsRequest](AnnotationFacetsRequest.md) |  | |

### Return type

[**AnnotationFacets**](AnnotationFacets.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## fetchCollectionApiUserCollectionsCollectionIdGet

> Collection fetchCollectionApiUserCollectionsCollectionIdGet(collectionId)

Fetch Collection

Retrieves collection by its id

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { FetchCollectionApiUserCollectionsCollectionIdGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
  } satisfies FetchCollectionApiUserCollectionsCollectionIdGetRequest;

  try {
    const data = await api.fetchCollectionApiUserCollectionsCollectionIdGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**Collection**](Collection.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## fetchCollectionDocumentApiUserCollectionsCollectionIdDocumentsDocumentIdGet

> DocumentDetail fetchCollectionDocumentApiUserCollectionsCollectionIdDocumentsDocumentIdGet(collectionId, documentId)

Fetch Collection Document

Retrieves the document with all its chunks and marks whether each chunk belongs to the collection. Collection-scoped (needs read access); corpus-only document reads stay under &#x60;&#x60;/api/documents&#x60;&#x60;.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { FetchCollectionDocumentApiUserCollectionsCollectionIdDocumentsDocumentIdGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    documentId: documentId_example,
  } satisfies FetchCollectionDocumentApiUserCollectionsCollectionIdDocumentsDocumentIdGetRequest;

  try {
    const data = await api.fetchCollectionDocumentApiUserCollectionsCollectionIdDocumentsDocumentIdGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **documentId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**DocumentDetail**](DocumentDetail.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## fetchCollectionsApiUserCollectionsGet

> Array&lt;Collection&gt; fetchCollectionsApiUserCollectionsGet()

Fetch Collections

Retrieves all collections for given user

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { FetchCollectionsApiUserCollectionsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  try {
    const data = await api.fetchCollectionsApiUserCollectionsGet();
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters

This endpoint does not need any parameter.

### Return type

[**Array&lt;Collection&gt;**](Collection.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## fetchDocumentApiDocumentDocumentIdGet

> Document fetchDocumentApiDocumentDocumentIdGet(documentId, collectionId)

Fetch Document

Retrieves a readable document by its id (a public one, or one of &#x60;&#x60;collection_id&#x60;&#x60;).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { FetchDocumentApiDocumentDocumentIdGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    documentId: documentId_example,
    // string | Read the document through this collection: needs read access to it, and the document must belong to it. Without it, only public documents are readable (#279). (optional)
    collectionId: collectionId_example,
  } satisfies FetchDocumentApiDocumentDocumentIdGetRequest;

  try {
    const data = await api.fetchDocumentApiDocumentDocumentIdGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **documentId** | `string` |  | [Defaults to `undefined`] |
| **collectionId** | `string` | Read the document through this collection: needs read access to it, and the document must belong to it. Without it, only public documents are readable (#279). | [Optional] [Defaults to `undefined`] |

### Return type

[**Document**](Document.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getAvailableSearchFiltersApiSearchFiltersGet

> SearchFiltersResponse getAvailableSearchFiltersApiSearchFiltersGet()

Get Available Search Filters

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { GetAvailableSearchFiltersApiSearchFiltersGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const api = new DefaultApi();

  try {
    const data = await api.getAvailableSearchFiltersApiSearchFiltersGet();
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters

This endpoint does not need any parameter.

### Return type

[**SearchFiltersResponse**](SearchFiltersResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getAvailableSearchVectorsApiSearchVectorsGet

> SearchVectorsResponse getAvailableSearchVectorsApiSearchVectorsGet()

Get Available Search Vectors

The search vectors a search request may select, and the default one.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { GetAvailableSearchVectorsApiSearchVectorsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const api = new DefaultApi();

  try {
    const data = await api.getAvailableSearchVectorsApiSearchVectorsGet();
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters

This endpoint does not need any parameter.

### Return type

[**SearchVectorsResponse**](SearchVectorsResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getAvalaibleRagConfigurationsApiRagConfigurationsGet

> Array&lt;RagRouteConfig&gt; getAvalaibleRagConfigurationsApiRagConfigurationsGet()

Get Avalaible Rag Configurations

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { GetAvalaibleRagConfigurationsApiRagConfigurationsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  try {
    const data = await api.getAvalaibleRagConfigurationsApiRagConfigurationsGet();
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters

This endpoint does not need any parameter.

### Return type

[**Array&lt;RagRouteConfig&gt;**](RagRouteConfig.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getChunksInRangeApiUserCollectionsCollectionIdDocumentsDocumentIdChunksRangeGet

> Array&lt;CollectionChunk | null&gt; getChunksInRangeApiUserCollectionsCollectionIdDocumentsDocumentIdChunksRangeGet(collectionId, documentId, orderGt, orderLt)

Get Chunks In Range

Returns all chunks of a document (also those outside the collection, marked by in_collection) with order strictly greater than order_gt and/or strictly less than order_lt. Used for bulk loading gaps and neighbours.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { GetChunksInRangeApiUserCollectionsCollectionIdDocumentsDocumentIdChunksRangeGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    documentId: documentId_example,
    // number (optional)
    orderGt: 56,
    // number (optional)
    orderLt: 56,
  } satisfies GetChunksInRangeApiUserCollectionsCollectionIdDocumentsDocumentIdChunksRangeGetRequest;

  try {
    const data = await api.getChunksInRangeApiUserCollectionsCollectionIdDocumentsDocumentIdChunksRangeGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **documentId** | `string` |  | [Defaults to `undefined`] |
| **orderGt** | `number` |  | [Optional] [Defaults to `undefined`] |
| **orderLt** | `number` |  | [Optional] [Defaults to `undefined`] |

### Return type

[**Array&lt;CollectionChunk | null&gt;**](CollectionChunk.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getCollectionDocumentChunksApiUserCollectionsCollectionIdDocumentsDocumentIdChunksGet

> Array&lt;CollectionChunk&gt; getCollectionDocumentChunksApiUserCollectionsCollectionIdDocumentsDocumentIdChunksGet(collectionId, documentId)

Get Collection Document Chunks

Returns the document\&#39;s chunks that belong to the collection, in order.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { GetCollectionDocumentChunksApiUserCollectionsCollectionIdDocumentsDocumentIdChunksGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    documentId: documentId_example,
  } satisfies GetCollectionDocumentChunksApiUserCollectionsCollectionIdDocumentsDocumentIdChunksGetRequest;

  try {
    const data = await api.getCollectionDocumentChunksApiUserCollectionsCollectionIdDocumentsDocumentIdChunksGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **documentId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**Array&lt;CollectionChunk&gt;**](CollectionChunk.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getCollectionDocumentsApiUserCollectionsCollectionIdDocumentsGet

> Array&lt;Document&gt; getCollectionDocumentsApiUserCollectionsCollectionIdDocumentsGet(collectionId)

Get Collection Documents

Returns documents which belong to collection given by id

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { GetCollectionDocumentsApiUserCollectionsCollectionIdDocumentsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
  } satisfies GetCollectionDocumentsApiUserCollectionsCollectionIdDocumentsGetRequest;

  try {
    const data = await api.getCollectionDocumentsApiUserCollectionsCollectionIdDocumentsGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**Array&lt;Document&gt;**](Document.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getCollectionMembersApiUserCollectionsCollectionIdMembersGet

> Array&lt;UserSearchResult&gt; getCollectionMembersApiUserCollectionsCollectionIdMembersGet(collectionId)

Get Collection Members

Returns the users a collection is currently shared with. Owner and shared users.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { GetCollectionMembersApiUserCollectionsCollectionIdMembersGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
  } satisfies GetCollectionMembersApiUserCollectionsCollectionIdMembersGetRequest;

  try {
    const data = await api.getCollectionMembersApiUserCollectionsCollectionIdMembersGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**Array&lt;UserSearchResult&gt;**](UserSearchResult.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getCollectionPeopleApiUserCollectionsCollectionIdPeopleGet

> Array&lt;CollectionPerson&gt; getCollectionPeopleApiUserCollectionsCollectionIdPeopleGet(collectionId)

Get Collection People

Returns the collection\&#39;s owner and the users it is shared with, with their names (to name who created or changed its annotations). Owner and shared users.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { GetCollectionPeopleApiUserCollectionsCollectionIdPeopleGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
  } satisfies GetCollectionPeopleApiUserCollectionsCollectionIdPeopleGetRequest;

  try {
    const data = await api.getCollectionPeopleApiUserCollectionsCollectionIdPeopleGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**Array&lt;CollectionPerson&gt;**](CollectionPerson.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getCollectionStatsApiUserCollectionsCollectionIdStatsGet

> CollectionStats getCollectionStatsApiUserCollectionsCollectionIdStatsGet(collectionId)

Get Collection Stats

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { GetCollectionStatsApiUserCollectionsCollectionIdStatsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
  } satisfies GetCollectionStatsApiUserCollectionsCollectionIdStatsGetRequest;

  try {
    const data = await api.getCollectionStatsApiUserCollectionsCollectionIdStatsGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**CollectionStats**](CollectionStats.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getCollectionTagsApiUserCollectionsCollectionIdTagsGet

> Array&lt;Tag&gt; getCollectionTagsApiUserCollectionsCollectionIdTagsGet(collectionId)

Get Collection Tags

Returns tags which belong to collection given by id

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { GetCollectionTagsApiUserCollectionsCollectionIdTagsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
  } satisfies GetCollectionTagsApiUserCollectionsCollectionIdTagsGetRequest;

  try {
    const data = await api.getCollectionTagsApiUserCollectionsCollectionIdTagsGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**Array&lt;Tag&gt;**](Tag.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getDocumentStatsApiUserCollectionsCollectionIdDocumentsDocumentIdStatsGet

> DocumentStats getDocumentStatsApiUserCollectionsCollectionIdDocumentsDocumentIdStatsGet(collectionId, documentId)

Get Document Stats

Returns per-document statistics within the given collection: chunks in collection / total, annotation count, distinct tag count, and the per-tag chunk limit of optimized AI suggestions (for the size warning before a run).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { GetDocumentStatsApiUserCollectionsCollectionIdDocumentsDocumentIdStatsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    documentId: documentId_example,
  } satisfies GetDocumentStatsApiUserCollectionsCollectionIdDocumentsDocumentIdStatsGetRequest;

  try {
    const data = await api.getDocumentStatsApiUserCollectionsCollectionIdDocumentsDocumentIdStatsGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **documentId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**DocumentStats**](DocumentStats.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getNeighbourChunkApiUserCollectionsCollectionIdDocumentsDocumentIdChunksNeighbourGet

> CollectionChunk getNeighbourChunkApiUserCollectionsCollectionIdDocumentsDocumentIdChunksNeighbourGet(collectionId, documentId, direction, boundaryOrder)

Get Neighbour Chunk

Returns the chunk immediately before (direction&#x3D;prev) or after (direction&#x3D;next) the given boundary_order within the document. Marks in_collection accordingly.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { GetNeighbourChunkApiUserCollectionsCollectionIdDocumentsDocumentIdChunksNeighbourGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    documentId: documentId_example,
    // string
    direction: direction_example,
    // number
    boundaryOrder: 56,
  } satisfies GetNeighbourChunkApiUserCollectionsCollectionIdDocumentsDocumentIdChunksNeighbourGetRequest;

  try {
    const data = await api.getNeighbourChunkApiUserCollectionsCollectionIdDocumentsDocumentIdChunksNeighbourGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **documentId** | `string` |  | [Defaults to `undefined`] |
| **direction** | `string` |  | [Defaults to `undefined`] |
| **boundaryOrder** | `number` |  | [Defaults to `undefined`] |

### Return type

[**CollectionChunk**](CollectionChunk.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getQuotaStatusApiQuotaGet

> QuotaStatusResponse getQuotaStatusApiQuotaGet()

Get Quota Status

Today\&#39;s (UTC) AI usage allowance of the caller: the signed-in account, else the guest of the request\&#39;s cookie (issued when missing). Amounts are estimates.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { GetQuotaStatusApiQuotaGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  try {
    const data = await api.getQuotaStatusApiQuotaGet();
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters

This endpoint does not need any parameter.

### Return type

[**QuotaStatusResponse**](QuotaStatusResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getTagApiTagsTagUuidGet

> Tag getTagApiTagsTagUuidGet(tagUuid)

Get Tag

Retrieve tag by its id

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { GetTagApiTagsTagUuidGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    tagUuid: tagUuid_example,
  } satisfies GetTagApiTagsTagUuidGetRequest;

  try {
    const data = await api.getTagApiTagsTagUuidGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **tagUuid** | `string` |  | [Defaults to `undefined`] |

### Return type

[**Tag**](Tag.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getTopicerConfigsApiAiTopicerConfigsGet

> TopicerConfigsResponse getTopicerConfigsApiAiTopicerConfigsGet()

Get Topicer Configs

The Topicer configurations (AI models) that suggestion requests may name in &#x60;&#x60;config_name&#x60;&#x60;, as Topicer lists them, and the server default. 503 when Topicer cannot be asked.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { GetTopicerConfigsApiAiTopicerConfigsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  try {
    const data = await api.getTopicerConfigsApiAiTopicerConfigsGet();
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters

This endpoint does not need any parameter.

### Return type

[**TopicerConfigsResponse**](TopicerConfigsResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## healthHealthGet

> any healthHealthGet()

Health

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { HealthHealthGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const api = new DefaultApi();

  try {
    const data = await api.healthHealthGet();
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters

This endpoint does not need any parameter.

### Return type

**any**

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listAnnotatedDocumentsApiUserCollectionsCollectionIdAnnotationsDocumentsGet

> Array&lt;AnnotatedDocument&gt; listAnnotatedDocumentsApiUserCollectionsCollectionIdAnnotationsDocumentsGet(collectionId, tagId, type, q, rankingQuery, textScope, documentId, yearMin, yearMax, titleContains, libraries, languages, attribute, unassigned, nearRelation, nearTagId, nearType, nearAttribute, nearDistance, nearUnit, nearDirection, nearAbsent)

List Annotated Documents

The documents with annotations matching the annotation query, with their counts, by title: the source filter\&#39;s choices. &#x60;&#x60;document_id&#x60;&#x60; is not applied (it is being chosen).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ListAnnotatedDocumentsApiUserCollectionsCollectionIdAnnotationsDocumentsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // Array<string> | Only annotations of these tags (repeat the parameter) (optional)
    tagId: ...,
    // Array<SpanType> | Only annotations of these types: pos (manual or approved), auto (unresolved suggestion), neg (rejected); default pos and auto (optional)
    type: ...,
    // string | Words that must each occur inside a word of the fields of text_scope, ignoring case (optional)
    q: q_example,
    // string | Modes semantic and hybrid: the text ranked by (separate from the filter words q, which always apply first); refused by the other modes (optional)
    rankingQuery: rankingQuery_example,
    // TextScope | Where the words of q must occur: annotation (the annotated text), context (left or right context) or both; each word may occur in another field (optional)
    textScope: ...,
    // Array<string> | Only annotations in these documents (optional)
    documentId: ...,
    // number | Only documents issued in or after this year (optional)
    yearMin: 56,
    // number | Only documents issued in or before this year (optional)
    yearMax: 56,
    // Array<string> | Only documents whose title matches one of these (each word inside a title word, any case) (optional)
    titleContains: ...,
    // Array<string> | Only documents of these libraries (optional)
    libraries: ...,
    // Array<string> | Only documents in these languages (optional)
    languages: ...,
    // Array<string> | Only annotations with this accepted attribute value, as <attribute id>:<value id> (repeat; values of one attribute match any, different attributes all) (optional)
    attribute: ...,
    // Array<string> | Only annotations without an accepted value of this attribute id (repeat) (optional)
    unassigned: ...,
    // NearRelation | Proximity (#333): only annotations with a neighbor annotation of the same document in this relation (within: at most near_distance near_unit between the spans; overlaps; contains; contained_by; same_document); the other near_ parameters apply only with it (optional)
    nearRelation: ...,
    // Array<string> | Proximity: neighbor tags (repeat; default any) (optional)
    nearTagId: ...,
    // Array<SpanType> | Proximity: neighbor types (default pos and auto) (optional)
    nearType: ...,
    // Array<string> | Proximity: neighbor attribute values, as <attribute id>:<value id> (repeat) (optional)
    nearAttribute: ...,
    // number | Proximity within: the largest gap (optional)
    nearDistance: 56,
    // DistanceUnit | Proximity within: words or chars (optional)
    nearUnit: ...,
    // NearDirection | Proximity within: where the neighbor lies (before or after the annotation, or either) (optional)
    nearDirection: ...,
    // boolean | Proximity: only annotations without such a neighbor (optional)
    nearAbsent: true,
  } satisfies ListAnnotatedDocumentsApiUserCollectionsCollectionIdAnnotationsDocumentsGetRequest;

  try {
    const data = await api.listAnnotatedDocumentsApiUserCollectionsCollectionIdAnnotationsDocumentsGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **tagId** | `Array<string>` | Only annotations of these tags (repeat the parameter) | [Optional] |
| **type** | `Array<SpanType>` | Only annotations of these types: pos (manual or approved), auto (unresolved suggestion), neg (rejected); default pos and auto | [Optional] |
| **q** | `string` | Words that must each occur inside a word of the fields of text_scope, ignoring case | [Optional] [Defaults to `undefined`] |
| **rankingQuery** | `string` | Modes semantic and hybrid: the text ranked by (separate from the filter words q, which always apply first); refused by the other modes | [Optional] [Defaults to `undefined`] |
| **textScope** | `TextScope` | Where the words of q must occur: annotation (the annotated text), context (left or right context) or both; each word may occur in another field | [Optional] [Defaults to `undefined`] [Enum: annotation, context, both] |
| **documentId** | `Array<string>` | Only annotations in these documents | [Optional] |
| **yearMin** | `number` | Only documents issued in or after this year | [Optional] [Defaults to `undefined`] |
| **yearMax** | `number` | Only documents issued in or before this year | [Optional] [Defaults to `undefined`] |
| **titleContains** | `Array<string>` | Only documents whose title matches one of these (each word inside a title word, any case) | [Optional] |
| **libraries** | `Array<string>` | Only documents of these libraries | [Optional] |
| **languages** | `Array<string>` | Only documents in these languages | [Optional] |
| **attribute** | `Array<string>` | Only annotations with this accepted attribute value, as &lt;attribute id&gt;:&lt;value id&gt; (repeat; values of one attribute match any, different attributes all) | [Optional] |
| **unassigned** | `Array<string>` | Only annotations without an accepted value of this attribute id (repeat) | [Optional] |
| **nearRelation** | `NearRelation` | Proximity (#333): only annotations with a neighbor annotation of the same document in this relation (within: at most near_distance near_unit between the spans; overlaps; contains; contained_by; same_document); the other near_ parameters apply only with it | [Optional] [Defaults to `undefined`] [Enum: within, overlaps, contains, contained_by, same_document] |
| **nearTagId** | `Array<string>` | Proximity: neighbor tags (repeat; default any) | [Optional] |
| **nearType** | `Array<SpanType>` | Proximity: neighbor types (default pos and auto) | [Optional] |
| **nearAttribute** | `Array<string>` | Proximity: neighbor attribute values, as &lt;attribute id&gt;:&lt;value id&gt; (repeat) | [Optional] |
| **nearDistance** | `number` | Proximity within: the largest gap | [Optional] [Defaults to `50`] |
| **nearUnit** | `DistanceUnit` | Proximity within: words or chars | [Optional] [Defaults to `undefined`] [Enum: words, chars] |
| **nearDirection** | `NearDirection` | Proximity within: where the neighbor lies (before or after the annotation, or either) | [Optional] [Defaults to `undefined`] [Enum: either, before, after] |
| **nearAbsent** | `boolean` | Proximity: only annotations without such a neighbor | [Optional] [Defaults to `false`] |

### Return type

[**Array&lt;AnnotatedDocument&gt;**](AnnotatedDocument.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listAttributeChangesApiUserCollectionsCollectionIdAnnotationsAnnotationIdAttributeChangesGet

> Array&lt;AttributeChange&gt; listAttributeChangesApiUserCollectionsCollectionIdAnnotationsAnnotationIdAttributeChangesGet(collectionId, annotationId)

List Attribute Changes

Who changed the annotation\&#39;s attribute values when (oldest first), manual or AI-assisted, with the attribute name and value labels as they were then.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ListAttributeChangesApiUserCollectionsCollectionIdAnnotationsAnnotationIdAttributeChangesGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    annotationId: annotationId_example,
  } satisfies ListAttributeChangesApiUserCollectionsCollectionIdAnnotationsAnnotationIdAttributeChangesGetRequest;

  try {
    const data = await api.listAttributeChangesApiUserCollectionsCollectionIdAnnotationsAnnotationIdAttributeChangesGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **annotationId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**Array&lt;AttributeChange&gt;**](AttributeChange.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listAttributesApiUserCollectionsCollectionIdAttributesGet

> Array&lt;Attribute&gt; listAttributesApiUserCollectionsCollectionIdAttributesGet(collectionId)

List Attributes

The collection\&#39;s attributes with their values (also retired ones), by name.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ListAttributesApiUserCollectionsCollectionIdAttributesGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
  } satisfies ListAttributesApiUserCollectionsCollectionIdAttributesGetRequest;

  try {
    const data = await api.listAttributesApiUserCollectionsCollectionIdAttributesGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**Array&lt;Attribute&gt;**](Attribute.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsGet

> AnnotationPage listCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsGet(collectionId, sort, descending, sortAttribute, limit, offset, annotationId, tagId, type, q, rankingQuery, textScope, documentId, yearMin, yearMax, titleContains, libraries, languages, attribute, unassigned, nearRelation, nearTagId, nearType, nearAttribute, nearDistance, nearUnit, nearDirection, nearAbsent, mode, k, similarTo, includeSource)

List Collection Annotations

One page of the collection\&#39;s annotations matching the annotation query as concordance rows (stored text, left and right context, tag, type, document title and year) and the number of all matches. Rows are in a total order, so paging is deterministic. Rows whose text is not derived for their current revision have &#x60;&#x60;textStatus&#x60;&#x60; other than &#x60;&#x60;ready&#x60;&#x60; and no text. A document filter this corpus database cannot evaluate is refused (422).  A ranked &#x60;&#x60;mode&#x60;&#x60; (#664) pages through its top &#x60;&#x60;k&#x60;&#x60; in relevance order, and &#x60;&#x60;result&#x60;&#x60; describes it (&#x60;&#x60;top_k&#x60;&#x60;, truncation, vector coverage). Text and context sorts are in Czech dictionary order and report &#x60;&#x60;unsortable&#x60;&#x60; rows (no current sort key yet, #666); sorting by context on a store without the sort keys answers 503, by an unknown attribute 404. Semantic and hybrid without a usable embedding service answer 503; a similar source without a current vector 400.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ListCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // AnnotationSort | Lexical mode: the row order, default document; ranked modes are in relevance order and take none (optional)
    sort: ...,
    // boolean | Lexical mode: reverse the sort; missing titles, years and attribute values stay last, rows without a text or context sort key move from first to last, ties stay by id (optional)
    descending: true,
    // string | Sort attribute: the attribute whose values order the rows (optional)
    sortAttribute: sortAttribute_example,
    // number (optional)
    limit: 56,
    // number (optional)
    offset: 56,
    // Array<string> | Only these annotations (optional)
    annotationId: ...,
    // Array<string> | Only annotations of these tags (repeat the parameter) (optional)
    tagId: ...,
    // Array<SpanType> | Only annotations of these types: pos (manual or approved), auto (unresolved suggestion), neg (rejected); default pos and auto (optional)
    type: ...,
    // string | Words that must each occur inside a word of the fields of text_scope, ignoring case (optional)
    q: q_example,
    // string | Modes semantic and hybrid: the text ranked by (separate from the filter words q, which always apply first); refused by the other modes (optional)
    rankingQuery: rankingQuery_example,
    // TextScope | Where the words of q must occur: annotation (the annotated text), context (left or right context) or both; each word may occur in another field (optional)
    textScope: ...,
    // Array<string> | Only annotations in these documents (optional)
    documentId: ...,
    // number | Only documents issued in or after this year (optional)
    yearMin: 56,
    // number | Only documents issued in or before this year (optional)
    yearMax: 56,
    // Array<string> | Only documents whose title matches one of these (each word inside a title word, any case) (optional)
    titleContains: ...,
    // Array<string> | Only documents of these libraries (optional)
    libraries: ...,
    // Array<string> | Only documents in these languages (optional)
    languages: ...,
    // Array<string> | Only annotations with this accepted attribute value, as <attribute id>:<value id> (repeat; values of one attribute match any, different attributes all) (optional)
    attribute: ...,
    // Array<string> | Only annotations without an accepted value of this attribute id (repeat) (optional)
    unassigned: ...,
    // NearRelation | Proximity (#333): only annotations with a neighbor annotation of the same document in this relation (within: at most near_distance near_unit between the spans; overlaps; contains; contained_by; same_document); the other near_ parameters apply only with it (optional)
    nearRelation: ...,
    // Array<string> | Proximity: neighbor tags (repeat; default any) (optional)
    nearTagId: ...,
    // Array<SpanType> | Proximity: neighbor types (default pos and auto) (optional)
    nearType: ...,
    // Array<string> | Proximity: neighbor attribute values, as <attribute id>:<value id> (repeat) (optional)
    nearAttribute: ...,
    // number | Proximity within: the largest gap (optional)
    nearDistance: 56,
    // DistanceUnit | Proximity within: words or chars (optional)
    nearUnit: ...,
    // NearDirection | Proximity within: where the neighbor lies (before or after the annotation, or either) (optional)
    nearDirection: ...,
    // boolean | Proximity: only annotations without such a neighbor (optional)
    nearAbsent: true,
    // RetrievalMode | lexical: every match of the filters; semantic: the k nearest in meaning to ranking_query; hybrid: the k best by meaning and BM25 of ranking_query; similar: the k nearest to the annotation similar_to (filters apply first) (optional)
    mode: ...,
    // number | Ranked modes: at most this many (optional)
    k: 56,
    // string | Mode similar: the source annotation id (optional)
    similarTo: similarTo_example,
    // boolean | Mode similar: rank the source annotation too (optional)
    includeSource: true,
  } satisfies ListCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsGetRequest;

  try {
    const data = await api.listCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **sort** | `AnnotationSort` | Lexical mode: the row order, default document; ranked modes are in relevance order and take none | [Optional] [Defaults to `undefined`] [Enum: document, year, text, left, right, attribute] |
| **descending** | `boolean` | Lexical mode: reverse the sort; missing titles, years and attribute values stay last, rows without a text or context sort key move from first to last, ties stay by id | [Optional] [Defaults to `false`] |
| **sortAttribute** | `string` | Sort attribute: the attribute whose values order the rows | [Optional] [Defaults to `undefined`] |
| **limit** | `number` |  | [Optional] [Defaults to `50`] |
| **offset** | `number` |  | [Optional] [Defaults to `0`] |
| **annotationId** | `Array<string>` | Only these annotations | [Optional] |
| **tagId** | `Array<string>` | Only annotations of these tags (repeat the parameter) | [Optional] |
| **type** | `Array<SpanType>` | Only annotations of these types: pos (manual or approved), auto (unresolved suggestion), neg (rejected); default pos and auto | [Optional] |
| **q** | `string` | Words that must each occur inside a word of the fields of text_scope, ignoring case | [Optional] [Defaults to `undefined`] |
| **rankingQuery** | `string` | Modes semantic and hybrid: the text ranked by (separate from the filter words q, which always apply first); refused by the other modes | [Optional] [Defaults to `undefined`] |
| **textScope** | `TextScope` | Where the words of q must occur: annotation (the annotated text), context (left or right context) or both; each word may occur in another field | [Optional] [Defaults to `undefined`] [Enum: annotation, context, both] |
| **documentId** | `Array<string>` | Only annotations in these documents | [Optional] |
| **yearMin** | `number` | Only documents issued in or after this year | [Optional] [Defaults to `undefined`] |
| **yearMax** | `number` | Only documents issued in or before this year | [Optional] [Defaults to `undefined`] |
| **titleContains** | `Array<string>` | Only documents whose title matches one of these (each word inside a title word, any case) | [Optional] |
| **libraries** | `Array<string>` | Only documents of these libraries | [Optional] |
| **languages** | `Array<string>` | Only documents in these languages | [Optional] |
| **attribute** | `Array<string>` | Only annotations with this accepted attribute value, as &lt;attribute id&gt;:&lt;value id&gt; (repeat; values of one attribute match any, different attributes all) | [Optional] |
| **unassigned** | `Array<string>` | Only annotations without an accepted value of this attribute id (repeat) | [Optional] |
| **nearRelation** | `NearRelation` | Proximity (#333): only annotations with a neighbor annotation of the same document in this relation (within: at most near_distance near_unit between the spans; overlaps; contains; contained_by; same_document); the other near_ parameters apply only with it | [Optional] [Defaults to `undefined`] [Enum: within, overlaps, contains, contained_by, same_document] |
| **nearTagId** | `Array<string>` | Proximity: neighbor tags (repeat; default any) | [Optional] |
| **nearType** | `Array<SpanType>` | Proximity: neighbor types (default pos and auto) | [Optional] |
| **nearAttribute** | `Array<string>` | Proximity: neighbor attribute values, as &lt;attribute id&gt;:&lt;value id&gt; (repeat) | [Optional] |
| **nearDistance** | `number` | Proximity within: the largest gap | [Optional] [Defaults to `50`] |
| **nearUnit** | `DistanceUnit` | Proximity within: words or chars | [Optional] [Defaults to `undefined`] [Enum: words, chars] |
| **nearDirection** | `NearDirection` | Proximity within: where the neighbor lies (before or after the annotation, or either) | [Optional] [Defaults to `undefined`] [Enum: either, before, after] |
| **nearAbsent** | `boolean` | Proximity: only annotations without such a neighbor | [Optional] [Defaults to `false`] |
| **mode** | `RetrievalMode` | lexical: every match of the filters; semantic: the k nearest in meaning to ranking_query; hybrid: the k best by meaning and BM25 of ranking_query; similar: the k nearest to the annotation similar_to (filters apply first) | [Optional] [Defaults to `undefined`] [Enum: lexical, semantic, hybrid, similar] |
| **k** | `number` | Ranked modes: at most this many | [Optional] [Defaults to `100`] |
| **similarTo** | `string` | Mode similar: the source annotation id | [Optional] [Defaults to `undefined`] |
| **includeSource** | `boolean` | Mode similar: rank the source annotation too | [Optional] [Defaults to `false`] |

### Return type

[**AnnotationPage**](AnnotationPage.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listEntitiesApiEntitiesGet

> EntityList listEntitiesApiEntitiesGet(q, type, birthYearMin, birthYearMax, deathYearMin, deathYearMax, limit, offset)

List Entities

Identities, also those without mentions, by name. With &#x60;&#x60;q&#x60;&#x60;, those with every word of it in the name, an alias or the description (whole words, ignoring case and diacritics), most relevant first; its first 1,000 results can be paged through. The year ranges are inclusive; an identity whose year is not known matches none.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ListEntitiesApiEntitiesGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const api = new DefaultApi();

  const body = {
    // string | words of the name, an alias or the description (optional)
    q: q_example,
    // string | e.g. person; all types without it (optional)
    type: type_example,
    // number (optional)
    birthYearMin: 56,
    // number (optional)
    birthYearMax: 56,
    // number (optional)
    deathYearMin: 56,
    // number (optional)
    deathYearMax: 56,
    // number (optional)
    limit: 56,
    // number (optional)
    offset: 56,
  } satisfies ListEntitiesApiEntitiesGetRequest;

  try {
    const data = await api.listEntitiesApiEntitiesGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **q** | `string` | words of the name, an alias or the description | [Optional] [Defaults to `&#39;&#39;`] |
| **type** | `string` | e.g. person; all types without it | [Optional] [Defaults to `undefined`] |
| **birthYearMin** | `number` |  | [Optional] [Defaults to `undefined`] |
| **birthYearMax** | `number` |  | [Optional] [Defaults to `undefined`] |
| **deathYearMin** | `number` |  | [Optional] [Defaults to `undefined`] |
| **deathYearMax** | `number` |  | [Optional] [Defaults to `undefined`] |
| **limit** | `number` |  | [Optional] [Defaults to `50`] |
| **offset** | `number` |  | [Optional] [Defaults to `0`] |

### Return type

[**EntityList**](EntityList.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listFixedSelectionAnnotationsApiUserCollectionsCollectionIdSavedSelectionsSelectionIdAnnotationsGet

> AnnotationPage listFixedSelectionAnnotationsApiUserCollectionsCollectionIdSavedSelectionsSelectionIdAnnotationsGet(collectionId, selectionId, sort, descending, sortAttribute, limit, offset)

List Fixed Selection Annotations

One page of a fixed selection\&#39;s annotations that still exist, as concordance rows as they are now (every status), in the concordance\&#39;s orders: exactly its members, never another annotation.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ListFixedSelectionAnnotationsApiUserCollectionsCollectionIdSavedSelectionsSelectionIdAnnotationsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    selectionId: selectionId_example,
    // AnnotationSort | The row order, default document (optional)
    sort: ...,
    // boolean | Reverse the sort (optional)
    descending: true,
    // string | Sort attribute: the attribute whose values order the rows (optional)
    sortAttribute: sortAttribute_example,
    // number (optional)
    limit: 56,
    // number (optional)
    offset: 56,
  } satisfies ListFixedSelectionAnnotationsApiUserCollectionsCollectionIdSavedSelectionsSelectionIdAnnotationsGetRequest;

  try {
    const data = await api.listFixedSelectionAnnotationsApiUserCollectionsCollectionIdSavedSelectionsSelectionIdAnnotationsGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **selectionId** | `string` |  | [Defaults to `undefined`] |
| **sort** | `AnnotationSort` | The row order, default document | [Optional] [Defaults to `undefined`] [Enum: document, year, text, left, right, attribute] |
| **descending** | `boolean` | Reverse the sort | [Optional] [Defaults to `false`] |
| **sortAttribute** | `string` | Sort attribute: the attribute whose values order the rows | [Optional] [Defaults to `undefined`] |
| **limit** | `number` |  | [Optional] [Defaults to `50`] |
| **offset** | `number` |  | [Optional] [Defaults to `0`] |

### Return type

[**AnnotationPage**](AnnotationPage.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listFixedSelectionMembersApiUserCollectionsCollectionIdSavedSelectionsSelectionIdMembersGet

> FixedSelectionMembers listFixedSelectionMembersApiUserCollectionsCollectionIdSavedSelectionsSelectionIdMembersGet(collectionId, selectionId)

List Fixed Selection Members

The annotations of a fixed selection in the order saved, each unchanged, changed or deleted since.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ListFixedSelectionMembersApiUserCollectionsCollectionIdSavedSelectionsSelectionIdMembersGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    selectionId: selectionId_example,
  } satisfies ListFixedSelectionMembersApiUserCollectionsCollectionIdSavedSelectionsSelectionIdMembersGetRequest;

  try {
    const data = await api.listFixedSelectionMembersApiUserCollectionsCollectionIdSavedSelectionsSelectionIdMembersGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **selectionId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**FixedSelectionMembers**](FixedSelectionMembers.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listSavedSelectionsApiUserCollectionsCollectionIdSavedSelectionsGet

> Array&lt;SavedSelection&gt; listSavedSelectionsApiUserCollectionsCollectionIdSavedSelectionsGet(collectionId)

List Saved Selections

The collection\&#39;s saved selections, by name. Owner and shared users.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ListSavedSelectionsApiUserCollectionsCollectionIdSavedSelectionsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
  } satisfies ListSavedSelectionsApiUserCollectionsCollectionIdSavedSelectionsGetRequest;

  try {
    const data = await api.listSavedSelectionsApiUserCollectionsCollectionIdSavedSelectionsGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**Array&lt;SavedSelection&gt;**](SavedSelection.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listSuggestionRunsApiAiSuggestionRunsGet

> Array&lt;AiSuggestionRunInfo&gt; listSuggestionRunsApiAiSuggestionRunsGet(collectionId, documentId)

List Suggestion Runs

Read run history for an accessible collection/document, newest first.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ListSuggestionRunsApiAiSuggestionRunsGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    documentId: documentId_example,
  } satisfies ListSuggestionRunsApiAiSuggestionRunsGetRequest;

  try {
    const data = await api.listSuggestionRunsApiAiSuggestionRunsGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **documentId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**Array&lt;AiSuggestionRunInfo&gt;**](AiSuggestionRunInfo.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## planAnnotationCheckApiAiCheckAnnotationsPlanPost

> CheckPlan planAnnotationCheckApiAiCheckAnnotationsPlanPost(checkAnnotationsRequest)

Plan Annotation Check

What a quality check of the set (#980) would review: readable and checkable annotations, whether a bound is needed, batches and the reservation estimate. No model call, no allowance used.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { PlanAnnotationCheckApiAiCheckAnnotationsPlanPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // CheckAnnotationsRequest
    checkAnnotationsRequest: ...,
  } satisfies PlanAnnotationCheckApiAiCheckAnnotationsPlanPostRequest;

  try {
    const data = await api.planAnnotationCheckApiAiCheckAnnotationsPlanPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **checkAnnotationsRequest** | [CheckAnnotationsRequest](CheckAnnotationsRequest.md) |  | |

### Return type

[**CheckPlan**](CheckPlan.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## queryCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsQueryPost

> AnnotationPage queryCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsQueryPost(collectionId, annotationListRequest)

Query Collection Annotations

The GET list of the annotation query as a request body (#821), for a query restricted to more &#x60;&#x60;annotation_ids&#x60;&#x60; than a URL can carry (at most 5,000): the same rows, order, paging and errors.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { QueryCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsQueryPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // AnnotationListRequest
    annotationListRequest: ...,
  } satisfies QueryCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsQueryPostRequest;

  try {
    const data = await api.queryCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsQueryPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **annotationListRequest** | [AnnotationListRequest](AnnotationListRequest.md) |  | |

### Return type

[**AnnotationPage**](AnnotationPage.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## questionApiQuestionPost

> SummaryResponse questionApiQuestionPost(questionRequest)

Question

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { QuestionApiQuestionPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // QuestionRequest
    questionRequest: ...,
  } satisfies QuestionApiQuestionPostRequest;

  try {
    const data = await api.questionApiQuestionPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **questionRequest** | [QuestionRequest](QuestionRequest.md) |  | |

### Return type

[**SummaryResponse**](SummaryResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **429** | The caller\&#39;s daily AI allowance has no room for the operation; nothing was generated. |  * Retry-After - Seconds until the allowance resets (UTC midnight) <br>  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## ragChatApiRagChatPost

> ragChatApiRagChatPost(ragChatRequest)

Rag Chat

Streams the answer of the Chat assistant\&#39;s configuration &#x60;&#x60;rag_id&#x60;&#x60; to &#x60;&#x60;question&#x60;&#x60; (#932) as NDJSON chat events (&#x60;&#x60;features/chat/schemas.ChatEvent&#x60;&#x60;), from the public corpus. The client sends the earlier turns with the chunk ids their citations refer to, never source text (#554). &#x60;&#x60;rag_id&#x60;&#x60; &#x60;&#x60;standard&#x60;&#x60; (#991): the side chats\&#39; own strategy over the public documents (one planning call, the passages its searches find; only the cited ones are sent, with their text), admitted as one operation of &#x60;&#x60;context_chat&#x60;&#x60;, as in the side chats. A configuration is admitted as one AI operation of the &#x60;&#x60;rag&#x60;&#x60; feature. Either before the stream (429).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { RagChatApiRagChatPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // RagChatRequest
    ragChatRequest: ...,
  } satisfies RagChatApiRagChatPostRequest;

  try {
    const data = await api.ragChatApiRagChatPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **ragChatRequest** | [RagChatRequest](RagChatRequest.md) |  | |

### Return type

`void` (Empty response body)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **429** | The caller\&#39;s daily AI allowance has no room for the operation; nothing was generated. |  * Retry-After - Seconds until the allowance resets (UTC midnight) <br>  |
| **400** | An unknown configuration or search vector. |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## rankedResultsDistributionsApiAnalyticsResultsDistributionsPost

> RankedResultsDistributions rankedResultsDistributionsApiAnalyticsResultsDistributionsPost(rankedResultsDistributionsRequest)

Ranked Results Distributions

Counts of the ranked results of one text-query search (#619): exactly the ids that &#x60;&#x60;POST /api/search/documents&#x60;&#x60; (&#x60;&#x60;ranked&#x60;&#x60;) or &#x60;&#x60;POST /api/search/passages&#x60;&#x60; (&#x60;&#x60;ranked_ids&#x60;&#x60;) returned, with that search\&#39;s criteria and collection, per publication year, source library and document language of their documents. Documents count once each; passages count as passages. Access and eligibility are checked again: ids the search could not return now (gone, no longer matching, outside the collection) are left out and reported (&#x60;&#x60;missing_count&#x60;&#x60;). The ranking\&#39;s description (&#x60;&#x60;ranking&#x60;&#x60;) is echoed with the configured limit; a bounded ranking describes the retrieved results only. Without a text query, or with an id named twice: 422; more ids than the mode\&#39;s limit or an unconfigured chunk filter: 400; a filter on a property the store does not record: 422.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { RankedResultsDistributionsApiAnalyticsResultsDistributionsPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // RankedResultsDistributionsRequest
    rankedResultsDistributionsRequest: ...,
  } satisfies RankedResultsDistributionsApiAnalyticsResultsDistributionsPostRequest;

  try {
    const data = await api.rankedResultsDistributionsApiAnalyticsResultsDistributionsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **rankedResultsDistributionsRequest** | [RankedResultsDistributionsRequest](RankedResultsDistributionsRequest.md) |  | |

### Return type

[**RankedResultsDistributions**](RankedResultsDistributions.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## readDocumentAdjacentChunksApiDocumentsDocumentIdChunksChunkIdAdjacentGet

> AdjacentChunks readDocumentAdjacentChunksApiDocumentsDocumentIdChunksChunkIdAdjacentGet(documentId, chunkId, direction, limit, collectionId)

Read Document Adjacent Chunks

Returns up to &#x60;&#x60;limit&#x60;&#x60; chunks directly before or after the chunk, in document order, without the chunk itself (readable documents only). Extends a passage read with &#x60;&#x60;/window&#x60;&#x60; without reading the document metadata or chunk count again.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ReadDocumentAdjacentChunksApiDocumentsDocumentIdChunksChunkIdAdjacentGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    documentId: documentId_example,
    // string
    chunkId: chunkId_example,
    // 'before' | 'after'
    direction: direction_example,
    // number (optional)
    limit: 56,
    // string | Read the document through this collection: needs read access to it, and the document must belong to it. Without it, only public documents are readable (#279). (optional)
    collectionId: collectionId_example,
  } satisfies ReadDocumentAdjacentChunksApiDocumentsDocumentIdChunksChunkIdAdjacentGetRequest;

  try {
    const data = await api.readDocumentAdjacentChunksApiDocumentsDocumentIdChunksChunkIdAdjacentGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **documentId** | `string` |  | [Defaults to `undefined`] |
| **chunkId** | `string` |  | [Defaults to `undefined`] |
| **direction** | `before`, `after` |  | [Defaults to `undefined`] [Enum: before, after] |
| **limit** | `number` |  | [Optional] [Defaults to `5`] |
| **collectionId** | `string` | Read the document through this collection: needs read access to it, and the document must belong to it. Without it, only public documents are readable (#279). | [Optional] [Defaults to `undefined`] |

### Return type

[**AdjacentChunks**](AdjacentChunks.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## readDocumentChunkWindowApiDocumentsDocumentIdChunksChunkIdWindowGet

> DocumentChunkWindow readDocumentChunkWindowApiDocumentsDocumentIdChunksChunkIdWindowGet(documentId, chunkId, before, after, collectionId)

Read Document Chunk Window

Returns the chunk and up to &#x60;&#x60;before&#x60;&#x60;/&#x60;&#x60;after&#x60;&#x60; neighbouring chunks of its (readable) document, in document order. Used to show a search hit in its context.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ReadDocumentChunkWindowApiDocumentsDocumentIdChunksChunkIdWindowGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    documentId: documentId_example,
    // string
    chunkId: chunkId_example,
    // number (optional)
    before: 56,
    // number (optional)
    after: 56,
    // string | Read the document through this collection: needs read access to it, and the document must belong to it. Without it, only public documents are readable (#279). (optional)
    collectionId: collectionId_example,
  } satisfies ReadDocumentChunkWindowApiDocumentsDocumentIdChunksChunkIdWindowGetRequest;

  try {
    const data = await api.readDocumentChunkWindowApiDocumentsDocumentIdChunksChunkIdWindowGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **documentId** | `string` |  | [Defaults to `undefined`] |
| **chunkId** | `string` |  | [Defaults to `undefined`] |
| **before** | `number` |  | [Optional] [Defaults to `3`] |
| **after** | `number` |  | [Optional] [Defaults to `3`] |
| **collectionId** | `string` | Read the document through this collection: needs read access to it, and the document must belong to it. Without it, only public documents are readable (#279). | [Optional] [Defaults to `undefined`] |

### Return type

[**DocumentChunkWindow**](DocumentChunkWindow.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## readDocumentPageAssetApiDocumentsDocumentIdPagesPageIdKindGet

> readDocumentPageAssetApiDocumentsDocumentIdPagesPageIdKindGet(documentId, pageId, kind, access)

Read Document Page Asset

Returns one asset of a page: &#x60;&#x60;image&#x60;&#x60; (the scan) or &#x60;&#x60;thumbnail&#x60;&#x60; (&#x60;&#x60;image/jpeg&#x60;&#x60;), or &#x60;&#x60;layout&#x60;&#x60; (the page layout file, &#x60;&#x60;application/json&#x60;&#x60;, docs/PAGE_LAYOUT.md). A public document\&#39;s assets need nothing else; another document\&#39;s need the &#x60;&#x60;access&#x60;&#x60; of its URL in a manifest read through a collection. 404 when it is not available or not readable. Answers &#x60;&#x60;If-None-Match&#x60;&#x60; with 304, after the same checks.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ReadDocumentPageAssetApiDocumentsDocumentIdPagesPageIdKindGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const api = new DefaultApi();

  const body = {
    // string
    documentId: documentId_example,
    // string
    pageId: pageId_example,
    // 'image' | 'layout' | 'thumbnail'
    kind: kind_example,
    // string | The signed access of a page manifest read through a collection; needed for a document that is not public. (optional)
    access: access_example,
  } satisfies ReadDocumentPageAssetApiDocumentsDocumentIdPagesPageIdKindGetRequest;

  try {
    const data = await api.readDocumentPageAssetApiDocumentsDocumentIdPagesPageIdKindGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **documentId** | `string` |  | [Defaults to `undefined`] |
| **pageId** | `string` |  | [Defaults to `undefined`] |
| **kind** | `image`, `layout`, `thumbnail` |  | [Defaults to `undefined`] [Enum: image, layout, thumbnail] |
| **access** | `string` | The signed access of a page manifest read through a collection; needed for a document that is not public. | [Optional] [Defaults to `undefined`] |

### Return type

`void` (Empty response body)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `image/jpeg`, `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | The page scan or thumbnail (JPEG) or the page layout file (JSON). |  -  |
| **304** | Not modified (&#x60;&#x60;If-None-Match&#x60;&#x60;). |  -  |
| **404** | Unknown document, or the asset is not available. |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## readDocumentPageChunksApiDocumentsDocumentIdChunksByPageGet

> PageChunks readDocumentPageChunksApiDocumentsDocumentIdChunksByPageGet(documentId, page, limit, collectionId)

Read Document Page Chunks

Returns, in document order, up to &#x60;&#x60;limit&#x60;&#x60; chunks whose page range (&#x60;&#x60;from_page&#x60;&#x60;.. &#x60;&#x60;to_page&#x60;&#x60;) includes page &#x60;&#x60;page&#x60;&#x60; (the page\&#39;s &#x60;&#x60;order&#x60;&#x60; in the page manifest), and whether more do (readable documents only). Used to open a page directly.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ReadDocumentPageChunksApiDocumentsDocumentIdChunksByPageGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    documentId: documentId_example,
    // number
    page: 56,
    // number (optional)
    limit: 56,
    // string | Read the document through this collection: needs read access to it, and the document must belong to it. Without it, only public documents are readable (#279). (optional)
    collectionId: collectionId_example,
  } satisfies ReadDocumentPageChunksApiDocumentsDocumentIdChunksByPageGetRequest;

  try {
    const data = await api.readDocumentPageChunksApiDocumentsDocumentIdChunksByPageGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **documentId** | `string` |  | [Defaults to `undefined`] |
| **page** | `number` |  | [Defaults to `undefined`] |
| **limit** | `number` |  | [Optional] [Defaults to `20`] |
| **collectionId** | `string` | Read the document through this collection: needs read access to it, and the document must belong to it. Without it, only public documents are readable (#279). | [Optional] [Defaults to `undefined`] |

### Return type

[**PageChunks**](PageChunks.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## readDocumentPagesApiDocumentsDocumentIdPagesGet

> DocumentPages readDocumentPagesApiDocumentsDocumentIdPagesGet(documentId, collectionId)

Read Document Pages

Returns the (readable) document\&#39;s pages in order, each with the URLs of its available image, layout file and thumbnail. Read through &#x60;&#x60;collection_id&#x60;&#x60;, a document that is not public gets signed asset URLs, valid while the user can read the collection and it holds the document. &#x60;&#x60;available&#x60;&#x60; is false, with no pages, for a document without imported pages (a text-only document).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ReadDocumentPagesApiDocumentsDocumentIdPagesGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    documentId: documentId_example,
    // string | Read the document through this collection: needs read access to it, and the document must belong to it. Without it, only public documents are readable (#279). (optional)
    collectionId: collectionId_example,
  } satisfies ReadDocumentPagesApiDocumentsDocumentIdPagesGetRequest;

  try {
    const data = await api.readDocumentPagesApiDocumentsDocumentIdPagesGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **documentId** | `string` |  | [Defaults to `undefined`] |
| **collectionId** | `string` | Read the document through this collection: needs read access to it, and the document must belong to it. Without it, only public documents are readable (#279). | [Optional] [Defaults to `undefined`] |

### Return type

[**DocumentPages**](DocumentPages.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## readDocumentsApiSearchDocumentsReadPost

> DocumentReadResponse readDocumentsApiSearchDocumentsReadPost(documentReadRequest)

Read Documents

A later page of a text-query document search (#607): up to 100 of its ranked documents, in that order, with their evidence chunks, read under the search\&#39;s criteria and collection again (access checked again); documents no longer eligible, or gone, are left out, and a chunk is returned only for its own document. Nothing is ranked.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ReadDocumentsApiSearchDocumentsReadPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // DocumentReadRequest
    documentReadRequest: ...,
  } satisfies ReadDocumentsApiSearchDocumentsReadPostRequest;

  try {
    const data = await api.readDocumentsApiSearchDocumentsReadPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **documentReadRequest** | [DocumentReadRequest](DocumentReadRequest.md) |  | |

### Return type

[**DocumentReadResponse**](DocumentReadResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## readEntityApiEntitiesEntityIdGet

> EntityDetail readEntityApiEntitiesEntityIdGet(entityId)

Read Entity

The identity and a summary of its mentions: counts, first and last year and name variants over all documents, and the public documents with most mentions. 404 for an unknown identity.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ReadEntityApiEntitiesEntityIdGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const api = new DefaultApi();

  const body = {
    // string
    entityId: entityId_example,
  } satisfies ReadEntityApiEntitiesEntityIdGetRequest;

  try {
    const data = await api.readEntityApiEntitiesEntityIdGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **entityId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**EntityDetail**](EntityDetail.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## readPassagesApiSearchPassagesReadPost

> PassageReadResponse readPassagesApiSearchPassagesReadPost(passageReadRequest)

Read Passages

A later page of a passage search (#611): the passages of up to 100 of its ranked ids, in that order, read under the search\&#39;s criteria and collection again (access checked again); ids that do not match them, or whose chunk is gone, are left out. Nothing is ranked.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ReadPassagesApiSearchPassagesReadPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // PassageReadRequest
    passageReadRequest: ...,
  } satisfies ReadPassagesApiSearchPassagesReadPostRequest;

  try {
    const data = await api.readPassagesApiSearchPassagesReadPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **passageReadRequest** | [PassageReadRequest](PassageReadRequest.md) |  | |

### Return type

[**PassageReadResponse**](PassageReadResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## readTagSpansApiTagSpansGet

> Array&lt;TagSpan&gt; readTagSpansApiTagSpansGet(collectionId, chunkId)

Read Tag Spans

Get stored TagSpans of a collection, optionally for one chunk.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ReadTagSpansApiTagSpansGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string | Collection whose annotations to return
    collectionId: collectionId_example,
    // string | Filter spans by chunk ID (optional)
    chunkId: chunkId_example,
  } satisfies ReadTagSpansApiTagSpansGetRequest;

  try {
    const data = await api.readTagSpansApiTagSpansGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` | Collection whose annotations to return | [Defaults to `undefined`] |
| **chunkId** | `string` | Filter spans by chunk ID | [Optional] [Defaults to `undefined`] |

### Return type

[**Array&lt;TagSpan&gt;**](TagSpan.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## readTagSpansBatchApiTagSpansBatchPost

> { [key: string]: Array&lt;TagSpan&gt;; } readTagSpansBatchApiTagSpansBatchPost(tagSpanBatchRequest)

Read Tag Spans Batch

Get stored TagSpans of a collection for multiple chunk IDs in a single request.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ReadTagSpansBatchApiTagSpansBatchPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // TagSpanBatchRequest
    tagSpanBatchRequest: ...,
  } satisfies ReadTagSpansBatchApiTagSpansBatchPostRequest;

  try {
    const data = await api.readTagSpansBatchApiTagSpansBatchPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **tagSpanBatchRequest** | [TagSpanBatchRequest](TagSpanBatchRequest.md) |  | |

### Return type

**{ [key: string]: Array<TagSpan>; }**

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## removeChunkFromCollectionApiUserCollectionsCollectionIdChunksChunkIdDelete

> CreateResponse removeChunkFromCollectionApiUserCollectionsCollectionIdChunksChunkIdDelete(collectionId, chunkId)

Remove Chunk From Collection

Removes a chunk from a user collection. Owner only. Removing a chunk that is not in the collection succeeds without a change; an unknown chunk is 404.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { RemoveChunkFromCollectionApiUserCollectionsCollectionIdChunksChunkIdDeleteRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    chunkId: chunkId_example,
  } satisfies RemoveChunkFromCollectionApiUserCollectionsCollectionIdChunksChunkIdDeleteRequest;

  try {
    const data = await api.removeChunkFromCollectionApiUserCollectionsCollectionIdChunksChunkIdDelete(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **chunkId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**CreateResponse**](CreateResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## removeDocumentFromCollectionApiUserCollectionsCollectionIdDocumentsDocumentIdDelete

> WriteResult removeDocumentFromCollectionApiUserCollectionsCollectionIdDocumentsDocumentIdDelete(collectionId, documentId)

Remove Document From Collection

Removes a document and its chunks from a collection. Owner only. If some chunks cannot be unlinked the document stays in the collection (&#x60;&#x60;outcome&#x60;&#x60; &#x60;&#x60;partial&#x60;&#x60;/&#x60;&#x60;failed&#x60;&#x60;). Removing a document that is not in the collection changes nothing; an unknown document is 404.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { RemoveDocumentFromCollectionApiUserCollectionsCollectionIdDocumentsDocumentIdDeleteRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    documentId: documentId_example,
  } satisfies RemoveDocumentFromCollectionApiUserCollectionsCollectionIdDocumentsDocumentIdDeleteRequest;

  try {
    const data = await api.removeDocumentFromCollectionApiUserCollectionsCollectionIdDocumentsDocumentIdDelete(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **documentId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**WriteResult**](WriteResult.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## requestCollectionExportApiExportsCollectionsPost

> CollectionExportTicket requestCollectionExportApiExportsCollectionsPost(collectionExportRequest)

Request Collection Export

Starts an export of whole collections (#656, docs/EXPORT_FORMAT.md): checks read access to each (404 for a collection the user cannot read) and returns a one-time download path, valid for &#x60;&#x60;expires_in&#x60;&#x60; seconds. Ends the user\&#39;s running export, if any (one per user).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { RequestCollectionExportApiExportsCollectionsPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // CollectionExportRequest
    collectionExportRequest: ...,
  } satisfies RequestCollectionExportApiExportsCollectionsPostRequest;

  try {
    const data = await api.requestCollectionExportApiExportsCollectionsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionExportRequest** | [CollectionExportRequest](CollectionExportRequest.md) |  | |

### Return type

[**CollectionExportTicket**](CollectionExportTicket.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## resolveCollectionAnnotationIdsApiUserCollectionsCollectionIdAnnotationsIdsPost

> AnnotationIds resolveCollectionAnnotationIdsApiUserCollectionsCollectionIdAnnotationsIdsPost(collectionId, annotationIdsRequest)

Resolve Collection Annotation Ids

The ids of all annotations matching the concordance filters now, or of those among &#x60;&#x60;within&#x60;&#x60; that match (which members of a selection the filters show). At most 5,000; a query matching more is refused (400), never truncated. A ranked &#x60;&#x60;ranking&#x60;&#x60; resolves exactly its top &#x60;&#x60;k&#x60;&#x60; (#664).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ResolveCollectionAnnotationIdsApiUserCollectionsCollectionIdAnnotationsIdsPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // AnnotationIdsRequest
    annotationIdsRequest: ...,
  } satisfies ResolveCollectionAnnotationIdsApiUserCollectionsCollectionIdAnnotationsIdsPostRequest;

  try {
    const data = await api.resolveCollectionAnnotationIdsApiUserCollectionsCollectionIdAnnotationsIdsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **annotationIdsRequest** | [AnnotationIdsRequest](AnnotationIdsRequest.md) |  | |

### Return type

[**AnnotationIds**](AnnotationIds.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## restoreCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsRestorePost

> AnnotationReviewResult restoreCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsRestorePost(collectionId, annotationRestoreRequest)

Restore Collection Annotations

Undo the last review or boundary change (#461): put back the previous values of up to 200 annotations of the collection, each only while it still has the version that change left. Per item like a review: &#x60;&#x60;edit_conflict&#x60;&#x60; for an annotation written since (not restored), &#x60;&#x60;find_annotation&#x60;&#x60; for one deleted meanwhile, &#x60;&#x60;check_range&#x60;&#x60; for a range that no longer fits the document\&#39;s text. Refused (400) where annotations have no edit versions.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { RestoreCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsRestorePostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // AnnotationRestoreRequest
    annotationRestoreRequest: ...,
  } satisfies RestoreCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsRestorePostRequest;

  try {
    const data = await api.restoreCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsRestorePost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **annotationRestoreRequest** | [AnnotationRestoreRequest](AnnotationRestoreRequest.md) |  | |

### Return type

[**AnnotationReviewResult**](AnnotationReviewResult.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## reviewCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsReviewPost

> AnnotationReviewResult reviewCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsReviewPost(collectionId, annotationReviewRequest)

Review Collection Annotations

Approve (&#x60;&#x60;pos&#x60;&#x60;), reject (&#x60;&#x60;neg&#x60;&#x60;, kept), retag or delete up to 200 annotations of the collection, each expected at its version in &#x60;&#x60;expected_versions&#x60;&#x60;. Best effort and per item: &#x60;&#x60;succeeded&#x60;&#x60; lists the changed annotations, &#x60;&#x60;failed&#x60;&#x60; the ones not changed or uncertain, those written by someone else since (&#x60;&#x60;edit_conflict&#x60;&#x60;) and the ids that are no annotation of the collection (&#x60;&#x60;find_annotation&#x60;&#x60;); &#x60;&#x60;versions&#x60;&#x60; the new versions. Nothing is rolled back.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ReviewCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsReviewPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // AnnotationReviewRequest
    annotationReviewRequest: ...,
  } satisfies ReviewCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsReviewPostRequest;

  try {
    const data = await api.reviewCollectionAnnotationsApiUserCollectionsCollectionIdAnnotationsReviewPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **annotationReviewRequest** | [AnnotationReviewRequest](AnnotationReviewRequest.md) |  | |

### Return type

[**AnnotationReviewResult**](AnnotationReviewResult.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## saveAppFeedbackApiV1FeedbackPost

> any saveAppFeedbackApiV1FeedbackPost(appFeedbackRequest)

Save App Feedback

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { SaveAppFeedbackApiV1FeedbackPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const api = new DefaultApi();

  const body = {
    // AppFeedbackRequest
    appFeedbackRequest: ...,
  } satisfies SaveAppFeedbackApiV1FeedbackPostRequest;

  try {
    const data = await api.saveAppFeedbackApiV1FeedbackPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **appFeedbackRequest** | [AppFeedbackRequest](AppFeedbackRequest.md) |  | |

### Return type

**any**

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## saveFeedbackApiRagFeedbackPost

> any saveFeedbackApiRagFeedbackPost(feedbackRequest)

Save Feedback

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { SaveFeedbackApiRagFeedbackPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // FeedbackRequest
    feedbackRequest: ...,
  } satisfies SaveFeedbackApiRagFeedbackPostRequest;

  try {
    const data = await api.saveFeedbackApiRagFeedbackPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **feedbackRequest** | [FeedbackRequest](FeedbackRequest.md) |  | |

### Return type

**any**

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## searchApiSearchPost

> SearchResponse searchApiSearchPost(searchRequest)

Search

Retrieval, plus the titles and summaries asked for. Those are skipped with a warning (&#x60;&#x60;quota_exhausted&#x60;&#x60;) when the daily AI allowance has no room; the results are not. A document or chunk filter on a property this corpus database does not record is rejected (422), never answered with no results.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { SearchApiSearchPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // SearchRequest
    searchRequest: ...,
  } satisfies SearchApiSearchPostRequest;

  try {
    const data = await api.searchApiSearchPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **searchRequest** | [SearchRequest](SearchRequest.md) |  | |

### Return type

[**SearchResponse**](SearchResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## searchDocumentsApiSearchDocumentsPost

> DocumentSearchResponse searchDocumentsApiSearchDocumentsPost(documentSearchRequest)

Search Documents

The documents matching search criteria, with the exact number of eligible documents. The filters select the same documents as &#x60;&#x60;GET /api/documents/browse&#x60;&#x60; and Analytics: chunk filters apply per dimension to the documents\&#39; chunk-value summaries.  Without a text query (#606): one page, ordered by publication year (oldest first, then id; documents without a year last); only the first &#x60;&#x60;QUERY_MAXIMUM_RESULTS&#x60;&#x60; (10 000) can be paged through (&#x60;&#x60;bounded&#x60;&#x60;), and a page past them is refused (400).  With a text query (#607): the ranking of distinct eligible documents, once, and its first page: the documents whose metadata holds every word of the query first, then the others by their best-matching chunk (which need not satisfy the chunk filters), each with that chunk as evidence. At most &#x60;&#x60;SEARCH_DOCUMENTS_METADATA_LIMIT&#x60;&#x60; metadata matches and &#x60;&#x60;SEARCH_DOCUMENTS_CHUNK_LIMIT&#x60;&#x60; ranked chunks (&#x60;&#x60;bounded&#x60;&#x60;, &#x60;&#x60;retrieval&#x60;&#x60;); later pages are read by id (&#x60;&#x60;POST /api/search/documents/read&#x60;&#x60;).  A filter on a property this corpus database does not record, also a chunk filter without the summaries, is rejected (422); an unconfigured chunk filter value is refused (400).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { SearchDocumentsApiSearchDocumentsPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // DocumentSearchRequest
    documentSearchRequest: ...,
  } satisfies SearchDocumentsApiSearchDocumentsPostRequest;

  try {
    const data = await api.searchDocumentsApiSearchDocumentsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **documentSearchRequest** | [DocumentSearchRequest](DocumentSearchRequest.md) |  | |

### Return type

[**DocumentSearchResponse**](DocumentSearchResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## searchPassagesApiSearchPassagesPost

> PassageSearchResponse searchPassagesApiSearchPassagesPost(passageSearchRequest)

Search Passages

The passages matching the search criteria (#605, #611): the ids of the ranked chunks, every chunk filter holding on the chunk itself, at most &#x60;&#x60;SEARCH_PASSAGES_LIMIT&#x60;&#x60;, with what they cover, and the first page of them in full. Later pages are read by id (&#x60;&#x60;POST /api/search/passages/read&#x60;&#x60;), not ranked again. No generated titles or summaries. A filter on a property this corpus database does not record is rejected (422).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { SearchPassagesApiSearchPassagesPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // PassageSearchRequest
    passageSearchRequest: ...,
  } satisfies SearchPassagesApiSearchPassagesPostRequest;

  try {
    const data = await api.searchPassagesApiSearchPassagesPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **passageSearchRequest** | [PassageSearchRequest](PassageSearchRequest.md) |  | |

### Return type

[**PassageSearchResponse**](PassageSearchResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## searchUsersApiUsersSearchGet

> Array&lt;UserSearchResult&gt; searchUsersApiUsersSearchGet(q)

Search Users

Search users by username substring. Returns at most 4 matches. Requires authentication.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { SearchUsersApiUsersSearchGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string | Username substring to search (min 3 characters)
    q: q_example,
  } satisfies SearchUsersApiUsersSearchGetRequest;

  try {
    const data = await api.searchUsersApiUsersSearchGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **q** | `string` | Username substring to search (min 3 characters) | [Defaults to `undefined`] |

### Return type

[**Array&lt;UserSearchResult&gt;**](UserSearchResult.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## shareCollectionApiUserCollectionsCollectionIdSharePost

> Collection shareCollectionApiUserCollectionsCollectionIdSharePost(collectionId, shareCollectionRequest)

Share Collection

Shares a collection with another user. Only the collection\&#39;s owner may share it.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { ShareCollectionApiUserCollectionsCollectionIdSharePostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // ShareCollectionRequest
    shareCollectionRequest: ...,
  } satisfies ShareCollectionApiUserCollectionsCollectionIdSharePostRequest;

  try {
    const data = await api.shareCollectionApiUserCollectionsCollectionIdSharePost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **shareCollectionRequest** | [ShareCollectionRequest](ShareCollectionRequest.md) |  | |

### Return type

[**Collection**](Collection.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## suggestSpansOptimizedApiAiSuggestSpansOptimizedPost

> suggestSpansOptimizedApiAiSuggestSpansOptimizedPost(suggestSpansRequest)

Suggest Spans Optimized

Optimized AI span suggestion: per tag, a hybrid search picks the document\&#39;s chunks most similar to the tag, at most &#x60;&#x60;TOPICER_MAX_CHUNKS_PER_TAG&#x60;&#x60; (never set by the caller), and only those are sent to the LLM with that tag. Results are streamed as they arrive, then a :class:&#x60;SuggestSpansRunEnd&#x60; that lists the tags that reached the limit.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { SuggestSpansOptimizedApiAiSuggestSpansOptimizedPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // SuggestSpansRequest
    suggestSpansRequest: ...,
  } satisfies SuggestSpansOptimizedApiAiSuggestSpansOptimizedPostRequest;

  try {
    const data = await api.suggestSpansOptimizedApiAiSuggestSpansOptimizedPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **suggestSpansRequest** | [SuggestSpansRequest](SuggestSpansRequest.md) |  | |

### Return type

`void` (Empty response body)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/x-ndjson`, `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Stream of SuggestSpansChunkResult, one JSON object per line, ended by one SuggestSpansRunEnd line (&#x60;&#x60;event &#x3D;&#x3D; \&#39;end\&#39;&#x60;&#x60;). |  -  |
| **429** | The caller\&#39;s daily AI allowance has no room for the operation; nothing was generated. |  * Retry-After - Seconds until the allowance resets (UTC midnight) <br>  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## suggestSpansSelectionApiAiSuggestSpansSelectionPost

> suggestSpansSelectionApiAiSuggestSpansSelectionPost(suggestSpansSelectionRequest)

Suggest Spans Selection

Run AI span suggestion on a single user-selected passage that may span multiple chunks of the collection. The frontend sends the chunk IDs in document order; offsets are measured in UTF-16 code units against the concatenation of their text.  The endpoint streams NDJSON (&#x60;&#x60;application/x-ndjson&#x60;&#x60;) — one :class:&#x60;SuggestSpansChunkResult&#x60; per proposal, then a :class:&#x60;SuggestSpansRunEnd&#x60; — so the UI can render suggestions incrementally and abort the run mid-flight by closing the connection.  Each persisted span is anchored on the chunk that contains its *start* offset (mirroring how non-AI cross-chunk spans are stored), not on the first chunk of the selection.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { SuggestSpansSelectionApiAiSuggestSpansSelectionPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // SuggestSpansSelectionRequest
    suggestSpansSelectionRequest: ...,
  } satisfies SuggestSpansSelectionApiAiSuggestSpansSelectionPostRequest;

  try {
    const data = await api.suggestSpansSelectionApiAiSuggestSpansSelectionPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **suggestSpansSelectionRequest** | [SuggestSpansSelectionRequest](SuggestSpansSelectionRequest.md) |  | |

### Return type

`void` (Empty response body)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/x-ndjson`, `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Stream of SuggestSpansChunkResult, one JSON object per line. One event per proposal (the persisted auto span, or &#x60;&#x60;unsaved&#x60;&#x60; with the reason); an event with empty &#x60;&#x60;spans&#x60;&#x60; and a populated &#x60;&#x60;error&#x60;&#x60; on Topicer failure; ended by one SuggestSpansRunEnd line (&#x60;&#x60;event &#x3D;&#x3D; \&#39;end\&#39;&#x60;&#x60;). |  -  |
| **429** | The caller\&#39;s daily AI allowance has no room for the operation; nothing was generated. |  * Retry-After - Seconds until the allowance resets (UTC midnight) <br>  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## suggestSpansThoroughApiAiSuggestSpansThoroughPost

> suggestSpansThoroughApiAiSuggestSpansThoroughPost(suggestSpansRequest)

Suggest Spans Thorough

Thorough AI span suggestion: every collection chunk in the document is sent to the LLM together with all selected tags.  Persists each accepted proposal as a span with type &#x60;&#x60;auto&#x60;&#x60;. The endpoint streams NDJSON lines (&#x60;&#x60;application/x-ndjson&#x60;&#x60;): one :class:&#x60;SuggestSpansChunkResult&#x60; per chunk, then a :class:&#x60;SuggestSpansRunEnd&#x60;.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { SuggestSpansThoroughApiAiSuggestSpansThoroughPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // SuggestSpansRequest
    suggestSpansRequest: ...,
  } satisfies SuggestSpansThoroughApiAiSuggestSpansThoroughPostRequest;

  try {
    const data = await api.suggestSpansThoroughApiAiSuggestSpansThoroughPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **suggestSpansRequest** | [SuggestSpansRequest](SuggestSpansRequest.md) |  | |

### Return type

`void` (Empty response body)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/x-ndjson`, `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Stream of SuggestSpansChunkResult, one JSON object per line, ended by one SuggestSpansRunEnd line (&#x60;&#x60;event &#x3D;&#x3D; \&#39;end\&#39;&#x60;&#x60;). |  -  |
| **429** | The caller\&#39;s daily AI allowance has no room for the operation; nothing was generated. |  * Retry-After - Seconds until the allowance resets (UTC midnight) <br>  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## textUploadAvailabilityApiTextDocumentsAvailabilityGet

> TextUploadAvailability textUploadAvailabilityApiTextDocumentsAvailabilityGet()

Text Upload Availability

Whether this server can take text uploads: the configured search vectors are approved for private text and the database declares what an upload writes. Reads only the schema; the details of a refusal are in the server log, not the response. The upload dialog and the preview deployment check it before anyone uploads (docs/TEXT_UPLOAD.md).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { TextUploadAvailabilityApiTextDocumentsAvailabilityGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const api = new DefaultApi();

  try {
    const data = await api.textUploadAvailabilityApiTextDocumentsAvailabilityGet();
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters

This endpoint does not need any parameter.

### Return type

[**TextUploadAvailability**](TextUploadAvailability.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## translateApiTranslationPost

> TranslationResponse translateApiTranslationPost(translationRequest)

Translate

Translates a text the page shows the user (#349) into &#x60;&#x60;target_language&#x60;&#x60;; signed in or not. An empty, blank or too long text is 422. One AI operation against the caller\&#39;s daily allowance (429 when refused); a failed model call 502. Nothing is stored.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { TranslateApiTranslationPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // TranslationRequest
    translationRequest: ...,
  } satisfies TranslateApiTranslationPostRequest;

  try {
    const data = await api.translateApiTranslationPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **translationRequest** | [TranslationRequest](TranslationRequest.md) |  | |

### Return type

[**TranslationResponse**](TranslationResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **429** | The caller\&#39;s daily AI allowance has no room for the operation; nothing was generated. |  * Retry-After - Seconds until the allowance resets (UTC midnight) <br>  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## ttsCapabilitiesApiTtsCapabilitiesGet

> SpeechCapabilities ttsCapabilitiesApiTtsCapabilitiesGet()

Tts Capabilities

The speech models, languages and voices the server allows, and whether it can synthesize.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { TtsCapabilitiesApiTtsCapabilitiesGetRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const api = new DefaultApi();

  try {
    const data = await api.ttsCapabilitiesApiTtsCapabilitiesGet();
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters

This endpoint does not need any parameter.

### Return type

[**SpeechCapabilities**](SpeechCapabilities.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## ttsLengthApiTtsLengthPost

> SpeechLengthResponse ttsLengthApiTtsLengthPost(speechLengthRequest)

Tts Length

How many characters reading a source aloud from its position would speak (#350), for the estimate of its allowance use shown before a long playback. Read under the caller\&#39;s access (404 when it is not readable); nothing is synthesized or charged.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { TtsLengthApiTtsLengthPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // SpeechLengthRequest
    speechLengthRequest: ...,
  } satisfies TtsLengthApiTtsLengthPostRequest;

  try {
    const data = await api.ttsLengthApiTtsLengthPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **speechLengthRequest** | [SpeechLengthRequest](SpeechLengthRequest.md) |  | |

### Return type

[**SpeechLengthResponse**](SpeechLengthResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## ttsSegmentApiTtsSegmentPost

> SpeechSegmentResponse ttsSegmentApiTtsSegmentPost(speechSegmentRequest)

Tts Segment

The next segment of a source read aloud (#350); signed in or not. A &#x60;&#x60;document&#x60;&#x60; source is read under the caller\&#39;s access to the document (and collection), checked for every segment: 404 when it is not readable (any more). A &#x60;&#x60;text&#x60;&#x60; source is spoken as given and reads no document. An unsupported model, language or voice is 422. One AI operation against the caller\&#39;s daily allowance (429 when refused); a failed synthesis 502, an unconfigured server 503.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { TtsSegmentApiTtsSegmentPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // SpeechSegmentRequest
    speechSegmentRequest: ...,
  } satisfies TtsSegmentApiTtsSegmentPostRequest;

  try {
    const data = await api.ttsSegmentApiTtsSegmentPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **speechSegmentRequest** | [SpeechSegmentRequest](SpeechSegmentRequest.md) |  | |

### Return type

[**SpeechSegmentResponse**](SpeechSegmentResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **429** | The caller\&#39;s daily AI allowance has no room for the operation; nothing was generated. |  * Retry-After - Seconds until the allowance resets (UTC midnight) <br>  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## ttsTextApiTtsTextPost

> SpeechTextResponse ttsTextApiTtsTextPost(speechTextRequest)

Tts Text

The next segment of a source as text, for the browser\&#39;s own speech (#350): the same segments and document access as &#x60;&#x60;/api/tts/segment&#x60;&#x60; (404 when the document is not readable any more), but nothing is synthesized, charged against the allowance or recorded.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { TtsTextApiTtsTextPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // SpeechTextRequest
    speechTextRequest: ...,
  } satisfies TtsTextApiTtsTextPostRequest;

  try {
    const data = await api.ttsTextApiTtsTextPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **speechTextRequest** | [SpeechTextRequest](SpeechTextRequest.md) |  | |

### Return type

[**SpeechTextResponse**](SpeechTextResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## unshareCollectionApiUserCollectionsCollectionIdShareUserIdDelete

> Collection unshareCollectionApiUserCollectionsCollectionIdShareUserIdDelete(collectionId, userId)

Unshare Collection

Revokes a collection share. Only the collection\&#39;s owner may unshare it.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { UnshareCollectionApiUserCollectionsCollectionIdShareUserIdDeleteRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    userId: 38400000-8cf0-11bd-b23e-10b96e4ef00d,
  } satisfies UnshareCollectionApiUserCollectionsCollectionIdShareUserIdDeleteRequest;

  try {
    const data = await api.unshareCollectionApiUserCollectionsCollectionIdShareUserIdDelete(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **userId** | `string` |  | [Defaults to `undefined`] |

### Return type

[**Collection**](Collection.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateAttributeApiUserCollectionsCollectionIdAttributesAttributeIdPatch

> Attribute updateAttributeApiUserCollectionsCollectionIdAttributesAttributeIdPatch(collectionId, attributeId, patchAttribute)

Update Attribute

Renames, describes, retires or restricts to tags an attribute. Annotations are not rewritten.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { UpdateAttributeApiUserCollectionsCollectionIdAttributesAttributeIdPatchRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    attributeId: attributeId_example,
    // PatchAttribute
    patchAttribute: ...,
  } satisfies UpdateAttributeApiUserCollectionsCollectionIdAttributesAttributeIdPatchRequest;

  try {
    const data = await api.updateAttributeApiUserCollectionsCollectionIdAttributesAttributeIdPatch(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **attributeId** | `string` |  | [Defaults to `undefined`] |
| **patchAttribute** | [PatchAttribute](PatchAttribute.md) |  | |

### Return type

[**Attribute**](Attribute.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesValueIdPatch

> Attribute updateAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesValueIdPatch(collectionId, attributeId, valueId, patchAttributeValue)

Update Attribute Value

Renames, describes or retires a value; its assignments stay.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { UpdateAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesValueIdPatchRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    attributeId: attributeId_example,
    // string
    valueId: valueId_example,
    // PatchAttributeValue
    patchAttributeValue: ...,
  } satisfies UpdateAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesValueIdPatchRequest;

  try {
    const data = await api.updateAttributeValueApiUserCollectionsCollectionIdAttributesAttributeIdValuesValueIdPatch(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **attributeId** | `string` |  | [Defaults to `undefined`] |
| **valueId** | `string` |  | [Defaults to `undefined`] |
| **patchAttributeValue** | [PatchAttributeValue](PatchAttributeValue.md) |  | |

### Return type

[**Attribute**](Attribute.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateCollectionApiUserCollectionsCollectionIdPatch

> Collection updateCollectionApiUserCollectionsCollectionIdPatch(collectionId, patchCollection)

Update Collection

Updates collection name/description/color. Owner only.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { UpdateCollectionApiUserCollectionsCollectionIdPatchRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // PatchCollection
    patchCollection: ...,
  } satisfies UpdateCollectionApiUserCollectionsCollectionIdPatchRequest;

  try {
    const data = await api.updateCollectionApiUserCollectionsCollectionIdPatch(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **patchCollection** | [PatchCollection](PatchCollection.md) |  | |

### Return type

[**Collection**](Collection.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateCollectionOwnerApiUserCollectionsCollectionIdOwnerPatch

> Collection updateCollectionOwnerApiUserCollectionsCollectionIdOwnerPatch(collectionId, patchCollectionOwner)

Update Collection Owner

Reassigns ownership of a collection to a different user. Admin only.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { UpdateCollectionOwnerApiUserCollectionsCollectionIdOwnerPatchRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // PatchCollectionOwner
    patchCollectionOwner: ...,
  } satisfies UpdateCollectionOwnerApiUserCollectionsCollectionIdOwnerPatchRequest;

  try {
    const data = await api.updateCollectionOwnerApiUserCollectionsCollectionIdOwnerPatch(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **patchCollectionOwner** | [PatchCollectionOwner](PatchCollectionOwner.md) |  | |

### Return type

[**Collection**](Collection.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsSelectionIdPatch

> SavedSelection updateSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsSelectionIdPatch(collectionId, selectionId, patchSavedSelection)

Update Saved Selection

Renames a saved selection and/or replaces a live filter\&#39;s query. Its creator and the collection owner.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { UpdateSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsSelectionIdPatchRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // string
    selectionId: selectionId_example,
    // PatchSavedSelection
    patchSavedSelection: ...,
  } satisfies UpdateSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsSelectionIdPatchRequest;

  try {
    const data = await api.updateSavedSelectionApiUserCollectionsCollectionIdSavedSelectionsSelectionIdPatch(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **selectionId** | `string` |  | [Defaults to `undefined`] |
| **patchSavedSelection** | [PatchSavedSelection](PatchSavedSelection.md) |  | |

### Return type

[**SavedSelection**](SavedSelection.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateTagApiTagsTagUuidPatch

> Tag updateTagApiTagsTagUuidPatch(tagUuid, patchTag)

Update Tag

Updates a tag. Fields that are omitted or null are kept; at least one field must have a value (422 otherwise).

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { UpdateTagApiTagsTagUuidPatchRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    tagUuid: tagUuid_example,
    // PatchTag
    patchTag: ...,
  } satisfies UpdateTagApiTagsTagUuidPatchRequest;

  try {
    const data = await api.updateTagApiTagsTagUuidPatch(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **tagUuid** | `string` |  | [Defaults to `undefined`] |
| **patchTag** | [PatchTag](PatchTag.md) |  | |

### Return type

[**Tag**](Tag.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateTagSpanApiTagSpansSpanIdPatch

> TagSpanWriteResult updateTagSpanApiTagSpansSpanIdPatch(spanId, collectionId, patchSpan, expectedVersion)

Update Tag Span

Update TagSpan\&#39;s information (start, end, tagId, ...). &#x60;&#x60;outcome&#x60;&#x60; is &#x60;&#x60;partial&#x60;&#x60; when the span was updated but its derived data (or a moved span\&#39;s chunk reference) could not be; saving again retries. A span written by someone else since &#x60;&#x60;expected_version&#x60;&#x60; is not changed (409), unless it already is as the patch asks.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { UpdateTagSpanApiTagSpansSpanIdPatchRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    spanId: spanId_example,
    // string | Collection of the span; a span of another collection is not found
    collectionId: collectionId_example,
    // PatchSpan
    patchSpan: ...,
    // number | The span\'s editVersion as the client knows it: when someone else wrote the span since, nothing is changed and the answer is 409 with the current span (``current``) (optional)
    expectedVersion: 56,
  } satisfies UpdateTagSpanApiTagSpansSpanIdPatchRequest;

  try {
    const data = await api.updateTagSpanApiTagSpansSpanIdPatch(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **spanId** | `string` |  | [Defaults to `undefined`] |
| **collectionId** | `string` | Collection of the span; a span of another collection is not found | [Defaults to `undefined`] |
| **patchSpan** | [PatchSpan](PatchSpan.md) |  | |
| **expectedVersion** | `number` | The span\&#39;s editVersion as the client knows it: when someone else wrote the span since, nothing is changed and the answer is 409 with the current span (&#x60;&#x60;current&#x60;&#x60;) | [Optional] [Defaults to `undefined`] |

### Return type

[**TagSpanWriteResult**](TagSpanWriteResult.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## uploadTextDocumentsApiUserCollectionsCollectionIdTextDocumentsPost

> TextUploadResponse uploadTextDocumentsApiUserCollectionsCollectionIdTextDocumentsPost(collectionId, files, metadata)

Upload Text Documents

Uploads private UTF-8 &#x60;&#x60;.txt&#x60;&#x60; files into the collection, each as a new document with embedded chunks, optionally with a metadata CSV (docs/TEXT_UPLOAD.md). Owner only. The body is read after the access check. Every file gets a result; an invalid file or CSV means nothing was saved. 503 when uploads are not enabled on this server.

### Example

```ts
import {
  Configuration,
  DefaultApi,
} from '';
import type { UploadTextDocumentsApiUserCollectionsCollectionIdTextDocumentsPostRequest } from '';

async function example() {
  console.log("🚀 Testing  SDK...");
  const config = new Configuration({ 
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DefaultApi(config);

  const body = {
    // string
    collectionId: collectionId_example,
    // Array<Blob> | The UTF-8 .txt files.
    files: /path/to/file.txt,
    // Blob | Optional metadata CSV (docs/TEXT_UPLOAD.md). (optional)
    metadata: BINARY_DATA_HERE,
  } satisfies UploadTextDocumentsApiUserCollectionsCollectionIdTextDocumentsPostRequest;

  try {
    const data = await api.uploadTextDocumentsApiUserCollectionsCollectionIdTextDocumentsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **collectionId** | `string` |  | [Defaults to `undefined`] |
| **files** | `Array<Blob>` | The UTF-8 .txt files. | |
| **metadata** | `Blob` | Optional metadata CSV (docs/TEXT_UPLOAD.md). | [Optional] [Defaults to `undefined`] |

### Return type

[**TextUploadResponse**](TextUploadResponse.md)

### Authorization

[OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `multipart/form-data`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

