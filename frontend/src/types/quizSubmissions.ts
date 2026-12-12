/** The filters QuizSubmissions.vue applies. See LMSQuizSubmission for the row shape. */
export interface QuizSubmissionFilters {
	review_status?: string
	quiz: string
	member: string
	course: string
}
