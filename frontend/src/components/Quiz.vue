<template>
	<AssessmentCard
		v-if="quiz.loading && !quiz.data"
		aria-busy="true"
		data-testid="quiz-skeleton"
	>
		<AssessmentCardHeader icon="lucide-circle-help" :title="__('Quiz')" />
		<div class="space-y-4 p-3.5">
			<Skeleton class="h-5 w-1/3 rounded-4" />
			<div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
				<Skeleton v-for="i in 4" :key="i" class="h-14 rounded-6" />
			</div>
			<div class="flex justify-end">
				<Skeleton class="h-8 w-24 rounded-4" />
			</div>
		</div>
	</AssessmentCard>
	<div v-else-if="quiz.data" class="space-y-4">
		<AssessmentCard>
			<AssessmentCardHeader
				icon="lucide-circle-help"
				:title="__('Quiz')"
				:subtitle="quizSubtitle"
			>
				<Badge v-if="quiz.data.enable_proctoring" theme="amber" size="sm">
					{{ __('Proctored') }}
				</Badge>
				<span
					v-if="attemptsLeft !== null"
					class="hidden text-xs text-ink-gray-5 sm:inline"
				>
					{{ attemptsLeftLabel(attemptsLeft) }}
				</span>
				<Badge
					v-if="
						activeQuestion > 0 && !quizSubmission.data && quiz.data.duration
					"
					data-testid="quiz-timer"
					size="sm"
					:theme="timerTheme"
				>
					<template #prefix>
						<span class="lucide-timer size-3" />
					</template>
					{{ formatTimer(timer) }}
				</Badge>
			</AssessmentCardHeader>

			<div
				v-if="
					activeQuestion > 0 &&
					!quizSubmission.data &&
					quiz.data.enable_proctoring
				"
				class="flex justify-end border-b border-outline-gray-1 px-3.5 py-2"
			>
				<ProctoringMonitor
					:max-violations="quiz.data.max_violations"
					:active="proctoringActive"
					:violation-count="violationCount"
					@violation="handleViolation"
					@warning="handleWarning"
					@camera-ready="() => {}"
					@camera-denied="() => {}"
				/>
			</div>

			<div v-if="activeQuestion == 0">
				<div
					v-if="introTips.length && questions.length && !attemptsExhausted"
					class="space-y-2 border-b border-outline-gray-1 p-3.5"
				>
					<div class="text-sm text-ink-gray-5">
						{{ __('Before you start') }}
					</div>
					<ol class="space-y-1.5">
						<li
							v-for="(tip, index) in introTips"
							:key="index"
							class="flex gap-x-2 text-p-base text-ink-gray-7"
						>
							<span class="shrink-0 font-mono text-ink-gray-4">
								{{ index + 1 }}
							</span>
							<span>{{ tip }}</span>
						</li>
					</ol>
				</div>

				<div class="space-y-3.5 p-3.5">
					<div class="text-base-semibold text-ink-gray-9">
						{{ quiz.data.title }}
					</div>
					<QuizStats
						:questions="questions.length"
						:duration="quiz.data.duration"
						:passingPercentage="quiz.data.passing_percentage"
						:attemptsLeft="attemptsLeft"
					/>

					<!-- Card #47: the two parts of a two-part test, spelled out before
					     the learner starts — what is checked automatically, what waits
					     for the teacher, and that solution files attach to the WHOLE
					     submission. Shown only when the quiz actually has open
					     questions, so a plain quiz starts exactly as before. -->
					<div
						v-if="quizHasOpenQuestions && !attemptsExhausted"
						class="space-y-1 rounded-6 border border-outline-gray-2 bg-surface-gray-1 p-3"
						data-testid="quiz-parts-composition"
					>
						<div class="text-sm-semibold text-ink-gray-8">
							{{ __('This test has two parts') }}
						</div>
						<p class="text-p-base text-ink-gray-7">
							{{
								__(
									'Part 1 · Auto-checked questions: {0}. Each answer is worth either full marks or zero.'
								).format(partCounts.auto)
							}}
						</p>
						<p class="text-p-base text-ink-gray-7">
							{{
								__(
									'Part 2 · Written-solution tasks checked by your teacher: {0}.'
								).format(partCounts.open)
							}}
						</p>
						<p class="text-p-sm text-ink-gray-5">
							{{
								__(
									'Solve the Part 2 tasks in writing and attach the files with your solutions in the «Solution files» panel while you take the test — one set of files for the whole test. A preliminary score for Part 1 appears right after you finish; the final result is set after your teacher’s review.'
								)
							}}
						</p>
					</div>

					<div
						v-if="
							quiz.data.enable_scheduling &&
							(quiz.data.schedule_start || quiz.data.schedule_end)
						"
						class="flex flex-wrap gap-x-4 gap-y-1 text-sm text-ink-gray-6"
					>
						<span
							v-if="quiz.data.schedule_start"
							class="inline-flex items-center gap-1.5"
						>
							<span class="lucide-calendar size-3.5" />
							{{ __('Opens') }}:
							{{
								formatScheduleDate(
									quiz.data.schedule_start_iso || quiz.data.schedule_start
								)
							}}
						</span>
						<span
							v-if="quiz.data.schedule_end"
							class="inline-flex items-center gap-1.5"
						>
							<span class="lucide-calendar-x size-3.5" />
							{{ __('Closes') }}:
							{{
								formatScheduleDate(
									quiz.data.schedule_end_iso || quiz.data.schedule_end
								)
							}}
						</span>
					</div>

					<template v-if="allQuestionsCredited">
						<!-- Every question already credited (#32): a retake has
						     nothing left to ask, so the pool is empty for a different
						     reason than an unfinished quiz. -->
						<FeedbackBanner :correct="true">
							{{
								__(
									'You have already answered every question of this quiz correctly. There is nothing left to retake.'
								)
							}}
						</FeedbackBanner>
						<Button v-if="inVideo" @click="props.backToVideo()">{{
							__('Resume Video')
						}}</Button>
					</template>
					<template v-else-if="!questions.length">
						<p class="text-p-base text-ink-gray-5">
							{{ __('This quiz has no questions available yet.') }}
						</p>
						<Button v-if="inVideo" @click="props.backToVideo()">{{
							__('Resume Video')
						}}</Button>
					</template>
					<template v-else-if="attemptsExhausted">
						<FeedbackBanner :correct="false">
							{{
								__(
									"You've used all {0} {1} for this quiz. Reach out to your instructor if you need to try again."
								).format(
									quiz.data.max_attempts,
									quiz.data.max_attempts == 1 ? __('attempt') : __('attempts')
								)
							}}
						</FeedbackBanner>
						<!-- No automatic report here either (#1102/#1103 item 2):
						     the per-question summary is never displayed on its own; the
						     history table below carries the «Report» action that opens
						     the modal for any finished attempt. -->
						<Button v-if="inVideo" @click="props.backToVideo()">{{
							__('Resume Video')
						}}</Button>
					</template>
					<template v-else-if="scheduleBlocked">
						<div
							data-testid="quiz-schedule-blocked"
							class="rounded-6 bg-surface-amber-1 px-4 py-3 text-p-base text-ink-amber-5"
						>
							{{ scheduleMessage }}
						</div>
						<Button v-if="inVideo" @click="props.backToVideo()">{{
							__('Resume Video')
						}}</Button>
					</template>
					<div v-else class="flex flex-wrap items-center justify-between gap-3">
						<span class="text-sm text-ink-gray-6">
							<template v-if="quiz.data.enable_proctoring && !cameraReady">
								{{
									__(
										'Position your face in the camera to enable the start button.'
									)
								}}
							</template>
							<template v-else-if="quiz.data.duration">
								{{ __('The timer starts as soon as you begin.') }}
							</template>
						</span>
						<div class="flex items-center gap-2">
							<Button v-if="inVideo" @click="props.backToVideo()">{{
								__('Resume Video')
							}}</Button>
							<Button
								variant="solid"
								:disabled="!!quiz.data.enable_proctoring && !cameraReady"
								@click="startQuiz"
							>
								{{ __('Start Quiz') }}
							</Button>
						</div>
					</div>

					<div
						v-if="
							quiz.data.enable_proctoring &&
							!attemptsExhausted &&
							!scheduleBlocked
						"
						class="grid gap-4 md:grid-cols-2"
					>
						<div
							class="flex flex-col overflow-hidden rounded-6 border border-outline-gray-2"
						>
							<div class="border-b border-outline-gray-1 px-3.5 py-2.5">
								<div class="text-sm-semibold text-ink-gray-8">
									{{ __('Camera Setup') }}
								</div>
							</div>
							<div class="flex min-h-[18rem] flex-1 flex-col p-3.5 md:min-h-0">
								<ProctoringMonitor
									class="flex min-h-0 flex-1 flex-col"
									:max-violations="quiz.data.max_violations"
									:active="false"
									:violation-count="violationCount"
									@camera-ready="cameraReady = true"
									@camera-lost="cameraReady = false"
									@camera-denied="() => {}"
									@violation="handleViolation"
									@warning="handleWarning"
								/>
							</div>
						</div>

						<div
							class="flex flex-col overflow-hidden rounded-6 border border-outline-gray-2"
						>
							<div class="border-b border-outline-gray-1 px-3.5 py-2.5">
								<div class="text-sm-semibold text-ink-gray-8">
									{{ __('Proctoring Rules') }}
								</div>
							</div>
							<div class="divide-y divide-outline-gray-1">
								<div
									v-for="rule in proctoringRules"
									:key="rule.icon"
									class="flex items-start gap-3 px-3.5 py-3"
								>
									<span
										:class="rule.icon"
										class="mt-0.5 size-4 shrink-0 text-ink-gray-5"
									/>
									<div>
										<div class="text-base text-ink-gray-8">
											{{ rule.title }}
										</div>
										<div class="mt-0.5 text-p-sm text-ink-gray-5">
											{{ rule.hint }}
										</div>
									</div>
								</div>
								<div
									class="flex items-start gap-3 bg-surface-orange-1 px-3.5 py-3"
								>
									<span
										class="lucide-alert-triangle mt-0.5 size-4 shrink-0 text-ink-orange-4"
									/>
									<div class="text-p-base text-ink-orange-5">
										{{
											__(
												'After {0} {1}, the quiz will be automatically submitted.'
											).format(
												quiz.data.max_violations,
												quiz.data.max_violations == 1
													? __('violation')
													: __('violations')
											)
										}}
									</div>
								</div>
							</div>
						</div>
					</div>
				</div>
			</div>

			<div v-else-if="!quizSubmission.data">
				<template v-for="(question, qtidx) in questions" :key="question.name">
					<div v-if="qtidx == activeQuestion - 1 && questionDetails.data">
						<div
							class="flex h-11 items-center gap-3 border-b border-outline-gray-1 bg-surface-gray-1 px-3.5"
						>
							<span class="shrink-0 text-sm text-ink-gray-5">
								{{
									__('Question {0} of {1}').format(
										activeQuestion,
										questions.length
									)
								}}
							</span>
							<Progress
								class="min-w-0 flex-1"
								size="sm"
								:value="(activeQuestion / questions.length) * 100"
							/>
							<span class="shrink-0 text-sm text-ink-gray-5">
								{{ question.marks }}
								{{ question.marks == 1 ? __('Mark') : __('Marks') }}
							</span>
						</div>

						<div class="space-y-3 p-3.5">
							<div class="space-y-1">
								<div class="text-sm text-ink-gray-5">
									{{
										questionDetails.data.type == 'Open Ended'
											? __('Answer with a written solution')
											: getInstructions(questionDetails.data)
									}}
								</div>
								<div
									class="text-p-base font-semibold text-ink-gray-9 break-words [&_img]:h-auto [&_img]:max-w-full"
									v-safe-html:rich="questionDetails.data.question"
								></div>
							</div>

							<div
								v-if="questionDetails.data.type == 'Choices'"
								class="flex flex-col gap-1.5"
							>
								<template v-for="index in MAX_OPTIONS" :key="index">
									<template v-if="questionDetails.data[`option_${index}`]">
										<OptionRow>
											<template #control>
												<input
													:type="
														questionDetails.data.multiple ? 'checkbox' : 'radio'
													"
													:name="`${optionGroup}-${activeQuestion}`"
													class="size-3.5 shrink-0 text-ink-gray-9 focus:ring-outline-elevation-2"
													:class="
														questionDetails.data.multiple
															? 'rounded-1'
															: 'border-outline-gray-4 bg-surface-base checked:border-4 checked:border-[color:var(--ink-gray-9)] checked:bg-surface-base checked:bg-none'
													"
													:disabled="!!showAnswers.length"
													:checked="!!selectedOptions[index - 1]"
													@change="markAnswer(index)"
												/>
											</template>
											<span
												v-safe-html:rich="
													questionDetails.data[`option_${index}`]
												"
											></span>
											<template
												v-if="showAnswers.length && quiz.data.show_answers"
												#end
											>
												<span
													v-if="showAnswers[index - 1] == 1"
													class="lucide-check-circle size-4 shrink-0 text-ink-green-4"
												/>
												<span
													v-else-if="showAnswers[index - 1] == 2"
													class="lucide-minus-circle size-4 shrink-0 text-ink-green-4"
												/>
												<span
													v-else-if="showAnswers[index - 1] == 0"
													class="lucide-x-circle size-4 shrink-0 text-ink-red-5"
												/>
											</template>
										</OptionRow>
										<div
											v-if="questionDetails.data[`explanation_${index}`]"
											v-show="showAnswers.length"
											class="break-words px-3 text-p-base text-ink-gray-7"
										>
											{{ questionDetails.data[`explanation_${index}`] }}
										</div>
									</template>
								</template>
								<FeedbackBanner
									v-if="showAnswers.length && quiz.data.show_answers"
									data-testid="quiz-feedback"
									:correct="choiceCorrect"
								>
									{{ choiceCorrect ? __('Correct') : __('Incorrect') }}
								</FeedbackBanner>
							</div>
							<div
								v-else-if="questionDetails.data.type == 'User Input'"
								class="space-y-3"
							>
								<FormControl
									v-model="possibleAnswer"
									class="lms-quiz-answer"
									:aria-label="__('Answer')"
									type="textarea"
									:disabled="showAnswers.length ? true : false"
								/>
								<FeedbackBanner
									v-if="showAnswers.length"
									data-testid="quiz-feedback"
									:correct="!!showAnswers[0]"
								>
									{{ showAnswers[0] ? __('Correct') : __('Incorrect') }}
								</FeedbackBanner>
							</div>
							<!-- Owner clarification #1902: a written-solution task carries no
							     free-text field. The answer IS the submission's single file
							     bundle (QuizFileAttachments below), so the question card
							     points there instead of offering an input. -->
							<div
								v-else
								class="space-y-2 rounded-6 border border-dashed border-outline-gray-2 bg-surface-gray-1 p-3"
								data-testid="quiz-open-ended-upload-note"
							>
								<div class="flex items-start gap-2">
									<span
										class="lucide-paperclip mt-0.5 size-4 shrink-0 text-ink-gray-5"
										aria-hidden="true"
									/>
									<p class="text-p-base text-ink-gray-7">
										{{
											__(
												'This task is answered with a written solution: solve it and attach the file with your work in the «Solution files» panel below — one set of files for the whole test.'
											)
										}}
									</p>
								</div>
							</div>

							<div class="flex flex-wrap items-center gap-4 pt-2">
								<div class="flex-1">
									<Checkbox
										v-if="!quiz.data.show_answers"
										:label="__('Mark for review')"
										:model-value="reviewQuestions.includes(activeQuestion)"
										@update:model-value="
											(checked) => markForReview(!!checked, activeQuestion)
										"
									/>
									<span
										v-else-if="questionDetails.data.type == 'Open Ended'"
										class="text-sm text-ink-gray-5"
									>
										{{ __('Marked by your instructor') }}
									</span>
								</div>
								<div class="flex flex-1 flex-wrap justify-end gap-2">
									<Button
										class="lms-quiz-secondary"
										v-if="!quiz.data.show_answers && activeQuestion > 1"
										@click="switchQuestion(activeQuestion - 1)"
									>
										<span>{{ __('Previous') }}</span>
									</Button>
									<Button
										class="lms-quiz-secondary"
										v-if="
											quiz.data.show_answers &&
											!showAnswers.length &&
											questionDetails.data.type != 'Open Ended'
										"
										variant="solid"
										@click="checkAnswer()"
									>
										<span>{{ __('Check') }}</span>
									</Button>
									<Button
										class="lms-quiz-secondary"
										v-else-if="activeQuestion != questions.length"
										:variant="quiz.data.show_answers ? 'solid' : 'subtle'"
										@click="
											quiz.data.show_answers
												? nextQuestion()
												: switchQuestion(activeQuestion + 1)
										"
									>
										<span>{{ __('Next') }}</span>
									</Button>
									<div
										v-if="activeQuestion == questions.length && !preview"
										class="flex items-center gap-2"
									>
										<Button
											v-if="!quiz.data.show_answers"
											class="lms-quiz-secondary"
											:label="__('Next question')"
											@click="switchQuestion(activeQuestion + 1)"
											:disabled="activeQuestion == questions.length"
										>
											<template #icon>
												<span class="lucide-chevron-right size-4" />
											</template>
										</Button>
										<Button
											class="lms-quiz-primary"
											variant="solid"
											@click="handleSubmitClick()"
										>
											<span>{{ __('Finish Quiz') }}</span>
										</Button>
									</div>
									<!-- Tutor customization: the quiz can be finished early from any
									     question, not only from the last one. -->
									<Button
										class="lms-quiz-primary"
										v-if="!preview && activeQuestion != questions.length"
										variant="solid"
										@click="handleSubmitClick()"
									>
										<span>{{ __('Finish Quiz') }}</span>
									</Button>
								</div>
							</div>
						</div>
					</div>
				</template>

				<!-- Card #47: the solution-files bundle, staged while the attempt is
				     being sat. One bundle per submission — never per question — and
				     finishing the quiz only fixes what is already staged, so the
				     upload happens here, not in one giant submit. -->
				<QuizFileAttachments
					v-if="
						quizHasOpenQuestions &&
						!preview &&
						activeQuestion > 0 &&
						!quizSubmission.data
					"
					:quiz="quiz.data.name"
					editable
					@state="draftFilesState = $event"
					@busy="fileBusy = $event"
				/>
			</div>

			<div v-else>
				<div
					v-if="
						quiz.data.enable_proctoring && submissionReason === 'max_violations'
					"
					class="border-b border-outline-red-2 bg-surface-red-2 px-3.5 py-3"
				>
					<div class="mb-1 flex items-center gap-2.5">
						<span class="lucide-shield-x size-4 shrink-0 text-ink-red-5" />
						<span class="text-sm-semibold text-ink-red-6">{{
							__('Maximum violations reached')
						}}</span>
					</div>
					<p class="ps-6.5 text-p-base text-ink-red-5">
						{{
							__(
								'This quiz was submitted automatically because you reached the maximum of {0} {1}. Reach out to your instructor if you need to try again.'
							).format(
								quiz.data.max_violations,
								quiz.data.max_violations == 1
									? __('violation')
									: __('violations')
							)
						}}
					</p>
				</div>
				<div class="space-y-3 p-3.5">
					<h2
						ref="summaryHeading"
						tabindex="-1"
						class="text-base-semibold text-ink-gray-9 outline-none"
					>
						{{ __('Quiz Summary') }}
					</h2>
					<!-- Tutor customization (#27): the saved verdict of the attempt,
					     shown for every quiz type. show_answers gates only the live
					     in-question verdicts, never this summary; nothing here can
					     reveal the answer key, because the payload carries only the
					     learner's own responses. -->
					<div
						role="status"
						aria-live="polite"
						class="space-y-2 rounded-6 border border-outline-gray-2 bg-surface-gray-1 p-3"
					>
						<!-- Card #47: the review state of a two-part attempt, in words -
						     the learner can never mistake the preliminary auto score
						     for the final one, nor miss that the teacher has checked.
						     Text + colour + icon, never colour alone. -->
						<div v-if="resultReviewStatus" class="flex items-center gap-2">
							<span
								class="inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium"
								:class="
									resultReviewStatus === 'final'
										? 'bg-surface-green-6 text-ink-green-1'
										: 'bg-surface-amber-1 text-ink-amber-6'
								"
								data-testid="quiz-review-status"
							>
								<span
									class="me-1 size-3"
									:class="
										resultReviewStatus === 'final'
											? 'lucide-check-check'
											: 'lucide-clock'
									"
									aria-hidden="true"
								/>
								{{ reviewStatusLabel(resultReviewStatus) }}
							</span>
						</div>
						<p v-else class="text-sm text-ink-blue-6">Проверено автоматически</p>
						<div class="flex items-start gap-2">
							<span
								class="lucide-check-circle mt-0.5 size-4 shrink-0 text-ink-gray-6"
							/>
							<p class="text-p-base text-ink-gray-7">
								{{
									__(
										'You got {0}% correct answers with a score of {1} out of {2}'
									).format(
										Math.ceil(quizSubmission.data.percentage),
										quizSubmission.data.score,
										quizSubmission.data.score_out_of
									)
								}}
							</p>
						</div>
						<p
							v-if="resultReviewStatus === 'pending_review'"
							class="ps-6 text-p-base text-ink-gray-6"
						>
							{{
								__(
									'Preliminary result - Part 1 (auto-checked): {0} of {1}. The written-solution tasks are checked by your teacher; the final score appears after the review.'
								).format(
									quizSubmission.data.auto_score ?? quizSubmission.data.score,
									quizSubmission.data.auto_score_out_of ??
										quizSubmission.data.score_out_of
								)
							}}
						</p>
					</div>
					<!-- Card #47: the submission's file bundle, read-only once the
					     attempt is finished - exactly what the teacher reviews. -->
					<QuizFileAttachments
						v-if="quizHasOpenQuestions && quizSubmission.data?.submission"
						:submission="quizSubmission.data.submission"
						class="mt-1"
					/>
					<!-- No automatic per-question report on the result screen
					     (#1102/#1103 item 2): reports open only from the «Report» action
					     of a history-table row, never on their own after a submission.
					     The score line above and the table below stay. -->
					<div
						v-if="
							!quiz.data.max_attempts ||
							(attempts.data?.length ?? 0) < quiz.data.max_attempts ||
							inVideo
						"
						class="flex items-center justify-end gap-x-2"
					>
						<Button v-if="inVideo" @click="props.backToVideo()">
							{{ __('Resume Video') }}
						</Button>
						<!-- The retake action (#32): available only while the configured
					     attempt count has room. The next pool contains uncredited
					     questions; earlier correct answers keep their credit. -->
						<Button
							v-if="
								!quiz.data.max_attempts ||
								(attempts.data?.length ?? 0) < quiz.data.max_attempts
							"
							@click="resetQuiz()"
						>
							{{ __('Retake') }}
						</Button>
					</div>
				</div>
			</div>
		</AssessmentCard>

		<div
			v-if="
				activeQuestion > 0 && quiz.data.enable_proctoring && summaryLog.length
			"
			class="overflow-hidden rounded-6 border border-outline-gray-2"
		>
			<div
				class="flex items-center justify-between border-b border-outline-gray-1 bg-surface-gray-1 px-3.5 py-2.5"
			>
				<span class="text-xs font-semibold text-ink-gray-8">{{
					__('Activity')
				}}</span>
				<span class="text-xs text-ink-gray-5"
					>{{ summaryLog.length }}
					{{ summaryLog.length == 1 ? __('event') : __('events') }}</span
				>
			</div>
			<div class="max-h-64 divide-y divide-outline-gray-1 overflow-y-auto">
				<div
					v-for="(entry, i) in summaryLog"
					:key="i"
					class="flex items-center gap-2.5 px-3.5 py-2.5"
				>
					<span
						class="size-1.5 shrink-0 rounded-full"
						:class="
							entry.severity === 'violation'
								? 'bg-surface-red-6'
								: 'bg-surface-orange-6'
						"
					/>
					<span class="flex-1 text-sm text-ink-gray-7">{{
						violationEventLabels[entry.eventType] || entry.eventType
					}}</span>
					<a
						v-if="safeUrl(entry.frame)"
						v-external
						:href="safeUrl(entry.frame)"
						class="shrink-0"
					>
						<img
							:src="safeUrl(entry.frame)"
							:alt="
								__('Camera at {0}').format(
									violationEventLabels[entry.eventType] || entry.eventType
								)
							"
							class="h-8 w-11 rounded-4 border object-cover"
						/>
					</a>
					<span
						class="shrink-0 text-xs font-medium uppercase tracking-wide"
						:class="
							entry.severity === 'violation'
								? 'text-ink-red-5'
								: 'text-ink-orange-5'
						"
					>
						{{
							entry.severity === 'violation' ? __('Violation') : __('Warning')
						}}
					</span>
				</div>
			</div>
		</div>

		<div
			v-if="activeQuestion > 0 && !quizSubmission.data"
			class="rounded-6 border border-outline-gray-2 p-3.5"
		>
			<div class="text-sm-semibold text-ink-gray-9">
				{{ __('Questions') }}
			</div>
			<nav
				:aria-label="__('Question navigation')"
				class="mt-2 flex flex-wrap items-center gap-2"
			>
				<button
					v-for="dot in attemptDots"
					:key="dot.number"
					type="button"
					:aria-label="
						reviewQuestions.includes(dot.number)
							? `${dot.label}: ${__('Mark for review')}`
							: dot.label
					"
					:data-flagged="reviewQuestions.includes(dot.number)"
					:title="dot.label"
					:aria-current="activeQuestion == dot.number ? 'page' : undefined"
					@click="switchQuestion(dot.number)"
					class="lms-question-dot flex h-6 w-6 cursor-pointer items-center justify-center rounded-full text-sm"
					:class="dotStateClass[dot.state]"
				>
					{{ dot.number }}
					<span
						v-if="
							activeQuestion == dot.number &&
							['correct', 'wrong'].includes(dot.state)
						"
						aria-hidden="true"
						class="lms-dot-verdict"
						:data-verdict="dot.state"
						>{{ dot.state === 'correct' ? '✓' : '×' }}</span
					>
				</button>
			</nav>
		</div>

		<div
			v-if="
				activeQuestion > 0 && !quizSubmission.data && reviewQuestions.length
			"
			class="rounded-6 border border-outline-gray-2 p-3.5"
		>
			<div class="text-sm-semibold text-ink-gray-9">
				{{ __('Questions marked for review') }}
			</div>
			<div class="mt-2 flex flex-wrap items-center gap-2">
				<button
					v-for="index in reviewQuestions"
					:key="index"
					type="button"
					@click="switchQuestion(index)"
					:aria-label="
						__('Question {0}: {1}').format(index, __('Mark for review'))
					"
					data-flagged="true"
					:aria-current="activeQuestion == index ? 'page' : undefined"
					class="lms-question-dot lms-dot-untouched flex h-6 w-6 cursor-pointer items-center justify-center rounded-full text-sm"
				>
					{{ index }}
				</button>
			</div>
		</div>

		<div
			v-if="
				quiz.data.show_submission_history &&
				attempts?.data &&
				attempts.data.length > 0
			"
			class="mt-10"
		>
			<ResponsiveListView
				:columns="getSubmissionColumns()"
				:rows="attempts.data ?? []"
				row-key="name"
				title-key="creation"
				:options="getSubmissionOptions()"
			>
				<!-- One action per row (#27): open this attempt's report modal. The
				     slot intercepts every column, so the others keep their default
				     text. -->
				<template #cell="{ column, row, value }">
					<Button
						v-if="column.key === 'report'"
						variant="subtle"
						size="sm"
						data-testid="attempt-report-button"
						:aria-label="__('Report for attempt {0}').format(row.idx)"
						@click="openAttemptReport(row)"
					>
						{{ __('Report') }}
					</Button>
					<template v-else-if="column.key === 'percentage'">
						{{ row.pending ? __('Awaiting grading') : value }}
						<span v-if="row.best" class="block text-xs text-ink-green-5">{{ __('Best attempt') }}</span>
					</template>
					<template v-else>{{ value }}</template>
				</template>
			</ResponsiveListView>
		</div>
	</div>
	<Dialog
		v-model:open="showSubmissionConfirmation"
		:title="__('Are you sure you want to submit the quiz?')"
		:actions="[
			{
				size: 'sm',
				label: __('Submit'),
				disabled: fileBusy,
				variant: 'solid',
				onClick() {
					if (fileBusy) return
					submitQuiz()
					showSubmissionConfirmation = false
				},
			},
		]"
	>
		<template #default>
			<div class="space-y-3">
				<template v-if="!quizHasOpenQuestions">
					<p
						v-if="questions.length - attemptedQuestions.length > 0"
						class="text-base text-ink-gray-6 leading-5"
					>
						{{
							__(
								'You have {0} unattempted {1}. They will be marked incorrect if you submit.'
							).format(
								questions.length - attemptedQuestions.length,
								questions.length - attemptedQuestions.length == 1
									? __('question')
									: __('questions')
							)
						}}
					</p>
					<p v-else class="text-base text-ink-gray-6 leading-5">
						{{ __('All questions have been attempted.') }}
					</p>
				</template>
				<!-- Card #47: what finishing a two-part test means - the parts
				     with their answered counts, the staged files, and the
				     preliminary/final distinction in words. Written-solution
				     tasks (#1902) are answered by the file bundle, so their
				     line quotes the task count and the staged files. -->
				<div
					v-if="quizHasOpenQuestions"
					class="space-y-1.5 rounded-6 border border-outline-gray-2 bg-surface-gray-1 p-3"
					data-testid="quiz-submit-parts"
				>
					<p class="text-p-base text-ink-gray-7">
						{{
							__('Part 1 · Auto-checked: answered {0} of {1}').format(
								partAttemptCounts.autoAnswered,
								partAttemptCounts.autoTotal
							)
						}}
					</p>
					<p class="text-p-base text-ink-gray-7">
						{{
							__(
								'Part 2 · Written-solution tasks: {0}. Files attached: {1}'
							).format(partAttemptCounts.openTotal, draftFilesCount)
						}}
					</p>
					<p v-if="fileBusy" role="status">{{ __('Please wait for the file upload to finish.') }}</p>
					<p v-else-if="!draftFilesCount" class="text-sm font-medium text-ink-orange-6">
						{{ __('No solution files attached. You cannot add them after submitting.') }}
					</p>
					<p class="text-p-sm text-ink-gray-5">
						{{
							__(
								'After you finish: a preliminary score for Part 1 is set automatically; your files are attached to the whole submission; the final result appears after your teacher’s review. Files cannot be changed after finishing.'
							)
						}}
					</p>
				</div>
				<div class="space-y-1.5">
					<div
						class="flex h-2.5 rounded-full overflow-hidden bg-surface-gray-3"
					>
						<div
							class="h-full rounded-full transition-all"
							:class="
								attemptedQuestions.length === questions.length
									? 'bg-surface-green-7'
									: 'bg-surface-green-7'
							"
							:style="{
								width:
									(attemptedQuestions.length / questions.length) * 100 + '%',
							}"
						/>
					</div>
					<div class="flex justify-between text-xs">
						<span class="text-ink-green-6 font-medium"
							>{{ attemptedQuestions.length }} {{ __('attempted') }}</span
						>
						<span
							:class="
								questions.length - attemptedQuestions.length > 0
									? 'text-ink-orange-6 font-medium'
									: 'text-ink-gray-5'
							"
						>
							{{ questions.length - attemptedQuestions.length }}
							{{ __('unattempted') }}
						</span>
					</div>
				</div>
			</div>
		</template>
	</Dialog>

	<!-- The per-attempt report (#27), opened from the history table's Report
	     action. Keyed by submission so opening a different attempt always
	     remounts with fresh resources. -->
	<QuizAttemptReportModal
		v-if="reportAttempt"
		:key="reportAttempt.name"
		:submission-name="reportAttempt.name"
		:attempt="reportAttempt"
		:questions-by-name="questionsByName"
		:can-view-correct-answers="reportShowsCorrectAnswers"
		@close="reportAttempt = null"
	/>
</template>
<script setup lang="ts">
import {
	Badge,
	Button,
	Checkbox,
	call,
	createResource,
	Dialog,
	FormControl,
	Progress,
	Skeleton,
	toast,
} from 'frappe-ui'
import type { FrappeResourceError } from 'frappe-ui'
import {
	computed,
	inject,
	nextTick,
	onMounted,
	onUnmounted,
	reactive,
	ref,
	useId,
	watch,
} from 'vue'
import { timeAgo } from '@/utils/format'
import { safeUrl } from '@/utils/safeUrl'
import {
	formatScheduleDate,
	useAssessmentSchedule,
} from '@/composables/useAssessmentSchedule'
import { markLessonProgress } from '@/utils/markLessonProgress'
import ResponsiveListView from '@/components/ResponsiveListView.vue'
import ProctoringMonitor from '@/components/ProctoringMonitor.vue'
import AssessmentCard from '@/components/Assessment/AssessmentCard.vue'
import AssessmentCardHeader from '@/components/Assessment/AssessmentCardHeader.vue'
import OptionRow from '@/components/Assessment/OptionRow.vue'
import FeedbackBanner from '@/components/Assessment/FeedbackBanner.vue'
import QuizStats from '@/components/Assessment/QuizStats.vue'
import QuizAttemptReportModal from '@/components/Assessment/QuizAttemptReportModal.vue'
import QuizFileAttachments from '@/components/Assessment/QuizFileAttachments.vue'
import { attemptsLeftLabel, formatQuizSubtitle, reviewStatusLabel } from '@/utils/quizSummary'
import type {
	AnswerVerdict,
	QuizAttempt,
	QuizDetails,
	QuizQuestionDetails,
	QuizQuestionRow,
	QuizSubmissionResult,
	QuizWithQuestions,
	SavedAnswer,
	SessionUser,
	StoredViolationRow,
	ViolationEvent,
	QuizReviewStatus,
} from '@/types'

type Answer = string | null | undefined
type SubmissionReason =
	| 'manual'
	| 'timer_expired'
	| 'max_violations'
	| 'browser_closed'

const user = inject<SessionUser>('$user')!
const activeQuestion = ref(0)
const currentQuestion = ref('')
const MAX_OPTIONS = 10
const selectedOptions = ref<number[]>(Array(MAX_OPTIONS).fill(0))

const showAnswers = reactive<AnswerVerdict[]>([])
const questions = ref<QuizQuestionRow[]>([])
const attemptedQuestions = ref<number[]>([])
const reviewQuestions = ref<number[]>([])
const showSubmissionConfirmation = ref(false)
const possibleAnswer = ref<string | null>(null)
const timer = ref(0)
const savedAnswers = ref<SavedAnswer[]>([])
// Per-question answer-check verdicts, keyed by question name. Persisted in the
// draft so a checked answer stays locked (and its verdict visible) after a page
// reload, instead of letting the learner re-answer and re-check.
const checkedVerdicts = ref<Record<string, AnswerVerdict[]>>({})
const deadline = ref<number | null>(null)
let restoringAnswer = false
let timerInterval: ReturnType<typeof setInterval> | undefined
const violationCount = ref(0)
const proctoringActive = ref(false)
const cameraReady = ref(false)
const violationLog = ref<ViolationEvent[]>([])
const submissionReason = ref<SubmissionReason | ''>('')
let submitTimeout: ReturnType<typeof setTimeout> | undefined

const props = withDefaults(
	defineProps<{
		quizName: string
		// Author preview: rendered as shipped, but writes nothing. A submission
		// here would be real, notify, and spend one of the author's attempts.
		preview?: boolean
		inVideo?: boolean
		backToVideo?: () => void
		// B11: open this specific attempt's report on arrival -- the homework
		// checklist's proof link names the very submission that earned the
		// pass, which may not be the newest attempt. Fetched through the
		// member-filtered list, so only the viewer's own attempt can open.
		reportSubmission?: string
	}>(),
	{
		preview: false,
		inVideo: false,
		backToVideo: () => {},
		reportSubmission: '',
	}
)

// Parents (the quiz page's homework banner) refresh live progress the moment
// an attempt lands (B11).
const emit = defineEmits<{ submitted: [] }>()

onMounted(() => {
	window.addEventListener('pagehide', handlePageHide)
	window.addEventListener('beforeunload', handleBeforeUnload)
})

onUnmounted(() => {
	window.removeEventListener('pagehide', handlePageHide)
	window.removeEventListener('beforeunload', handleBeforeUnload)
	saveCurrentAnswer()
	stopTimer()
})

// Oldest first. violationLog is built newest-first for the on-screen activity
// list, but the server derives the stored violation count from this payload, so
// it ships in the order the events actually happened.
// withFrames=false for the pagehide beacon: that goes out as a query string, and a
// handful of base64 stills would push it past the URL limit and drop the log
// entirely. The events matter more there than the pictures of them.
const serialiseViolationLog = (withFrames = true): string =>
	JSON.stringify(
		[...violationLog.value]
			.reverse()
			.map(({ frame, ...event }) => (withFrames ? { ...event, frame } : event))
	)

const handlePageHide = (): void => {
	if (props.preview) return
	// Tutor customization: quizzes are not auto-submitted on close. Progress is
	// saved on the device so the learner can return. Proctored attempts are the
	// exception: closing mid-attempt must end it and report the violation log.
	saveCurrentAnswer()
	if (
		quiz.data?.enable_proctoring &&
		proctoringActive.value &&
		activeQuestion.value > 0 &&
		!quizSubmission.data &&
		quiz.data
	) {
		const params = new URLSearchParams({
			quiz: quiz.data.name,
			results: JSON.stringify(savedAnswers.value),
			violation_count: String(violationCount.value),
			submission_reason: 'browser_closed',
		})
		// The offered pool rides along here too (#32): the beacon is a submit
		// like any other, and its denominator must not default to the strict
		// whole-quiz reading for want of a declaration.
		params.set(
			'question_pool',
			JSON.stringify(questions.value.map((row) => row.question))
		)
		// Beacons go out as a query string, so only spend the URL budget on the
		// log when there is one.
		if (violationLog.value.length) {
			params.set('violation_events', serialiseViolationLog(false))
		}

		navigator.sendBeacon(
			'/api/method/lms.lms.doctype.lms_quiz.lms_quiz.submit_quiz?' +
				params.toString()
		)
	}
}

const handleBeforeUnload = (event: BeforeUnloadEvent): void => {
	if (
		!quiz.data?.enable_proctoring ||
		!proctoringActive.value ||
		activeQuestion.value <= 0 ||
		quizSubmission.data
	)
		return
	recordCurrentAttempt()
	event.preventDefault()
	event.returnValue = ''
}

// Quiz doc + every question's content in one round trip. The lesson-side
// quiz used to fetch the quiz, then fire one get_question_details per
// question as the learner advanced. Pulling them all up front lets the
// activeQuestion watcher read from a local map instead of round-tripping.
const questionsByName = ref<Record<string, QuizQuestionDetails>>({})
// Native radios group by name across the page, and a lesson can show two quizzes.
const optionGroup = useId()

const quiz = createResource<QuizDetails>({
	url: 'lms.lms.utils.get_quiz_with_questions',
	makeParams() {
		return { quiz: props.quizName }
	},
	// Keep this resource instance-local: its callbacks update component-local
	// question and timer state on every mount.
	auto: true,
	transform(data: QuizWithQuestions) {
		const quizDoc = data?.quiz || ({} as QuizDetails)
		quizDoc.duration = parseInt(String(quizDoc.duration))
		questionsByName.value = data?.questions_by_name || {}
		return quizDoc
	},
	onSuccess() {
		populateQuestions()
		setupTimer()
		restoreDraft()
		if (quiz.data?.max_attempts || quiz.data?.show_submission_history) attempts.reload()
	},
})

const populateQuestions = () => {
	const data = quiz.data
	const rawQuestions = Array.isArray(data?.questions) ? data.questions : []
	// Drop rows whose linked question no longer resolves (e.g. the question
	// was deleted while still referenced by the quiz). Keeping a phantom row
	// lets questionDetails.data go null mid-quiz and crash getAnswers and the
	// unload handlers, which, since the quiz now mounts inline in the lesson,
	// blanks the whole lesson view.
	const resolvable = rawQuestions.filter(
		(row: QuizQuestionRow) =>
			row?.question && questionsByName.value[row.question]
	)
	// A retake asks only the never-credited questions (#32). The preview is
	// rendered as shipped, so the author's own credits never hide content.
	const offered = props.preview
		? resolvable
		: resolvable.filter(
				(row: QuizQuestionRow) => !creditedQuestionNames.value.has(row.question)
		  )
	if (data?.shuffle_questions) {
		let next = shuffleArray([...offered])
		if (data.limit_questions_to) {
			next = next.slice(0, data.limit_questions_to)
		}
		questions.value = next
	} else {
		questions.value = offered
	}
	// F03 / round 7: while an attempt is being sat, its composition is the
	// offered pool. After a pass the pool empties and the saved rows of the
	// newest submission (the watch above) take over -- never the quiz total,
	// which would misdescribe a series of partial retakes.
	if (questions.value.length) {
		lastAttemptTypes.value = questions.value.map(
			(row: QuizQuestionRow) => questionsByName.value[row.question]?.type
		)
	}
}

const setupTimer = () => {
	// resetQuiz() reaches here from the quizName watcher, which fires before the
	// new quiz has loaded — and on the very first navigation quiz.data is still
	// null. Throwing here would abort the watcher before it can reload.
	timer.value = quiz.data?.duration ? quiz.data.duration * 60 : 0
}

const stopTimer = () => {
	clearInterval(timerInterval)
	timerInterval = undefined
	// submitQuiz() defers createSubmission() by 500ms so the last answer can be
	// written to localStorage first. Left pending, it fires against an unmounted
	// or already-switched component and marks progress on the wrong lesson.
	waitingForFiles = undefined
	clearTimeout(submitTimeout)
	submitTimeout = undefined
}

const startTimer = () => {
	// The same instance can start a quiz more than once — a retake, or the
	// component reused for another quiz. Without this, each start leaves the
	// previous interval running and every one of them submits on expiry.
	stopTimer()
	const updateTimer = () => {
		timer.value = Math.max(
			0,
			Math.ceil(((deadline.value ?? 0) - Date.now()) / 1000)
		)
		if (timer.value === 0) {
			clearInterval(timerInterval)
			stopTimer()
			submitQuiz('timer_expired')
		}
	}
	updateTimer()
	if (timer.value === 0) return
	timerInterval = setInterval(() => {
		updateTimer()
	}, 1000)
}

const formatTimer = (seconds: number): string => {
	const hrs = Math.floor(seconds / 3600)
		.toString()
		.padStart(2, '0')
	const mins = Math.floor((seconds % 3600) / 60)
		.toString()
		.padStart(2, '0')
	const secs = (seconds % 60).toString().padStart(2, '0')
	return hrs != '00' ? `${hrs}:${mins}:${secs}` : `${mins}:${secs}`
}

const timerUrgency = computed(() => {
	if (!quiz.data?.duration) return 'normal'
	const pct = timer.value / (quiz.data.duration * 60)
	if (pct <= 0.1) return 'critical'
	if (pct <= 0.25) return 'warning'
	return 'normal'
})

// frappe-ui 1.0 has no orange Badge theme; amber is the warning tone.
const timerTheme = computed<'red' | 'amber' | 'gray'>(() => {
	if (timerUrgency.value === 'critical') return 'red'
	if (timerUrgency.value === 'warning') return 'amber'
	return 'gray'
})

const attemptsLeft = computed(() => {
	if (!quiz.data?.max_attempts) return null
	return Math.max(quiz.data.max_attempts - (attempts.data?.length ?? 0), 0)
})

const quizSubtitle = computed(() => {
	// F03: while a finished attempt's result is on screen, the header
	// describes THAT attempt -- the composition the attempt covered -- never
	// the retake pool, which drops every credited question and would read as
	// "0 questions" right after a 100% pass or on a reload of a fully
	// credited quiz.
	if (
		(quizSubmission.data || !questions.value.length) &&
		lastAttemptTypes.value.length
	) {
		return formatQuizSubtitle(lastAttemptTypes.value, quiz.data?.passing_percentage)
	}
	return formatQuizSubtitle(
		questions.value.map((row) => questionsByName.value[row.question]?.type),
		quiz.data?.passing_percentage
	)
})


const introTips = computed(() => {
	if (!quiz.data) return []
	const proctored = quiz.data.enable_proctoring
	const tips: string[] = []
	if (props.inVideo) tips.push(__('Complete the quiz to continue the video.'))
	if (
		!props.preview &&
		creditedQuestionNames.value.size &&
		questions.value.length
	) {
		// What a retake is (#32): the credited answers of earlier attempts
		// already count, and only the rest is asked now.
		tips.push(
			__(
				'You already have {0} credited {1} from earlier attempts. This attempt covers the remaining {2} {3}.'
			).format(
				creditedQuestionNames.value.size,
				creditedQuestionNames.value.size == 1 ? __('answer') : __('answers'),
				questions.value.length,
				questions.value.length == 1 ? __('question') : __('questions')
			)
		)
	}
	if (!proctored) {
		tips.push(
			__(
				'Use "Mark for Review" to flag questions you want to revisit before submitting.'
			),
			__(
				'Answer all questions before you submit. You can navigate freely between them.'
			)
		)
	}
	if (proctored) {
		tips.push(
			__('Closing or refreshing the page will submit your quiz automatically.')
		)
	} else {
		tips.push(
			__(
				'Your answers are saved automatically on this device. You can return to this quiz later.'
			)
		)
	}
	if (!proctored && quiz.data.duration) {
		tips.push(
			__('The quiz will be submitted automatically when the timer runs out.')
		)
	}
	if (quiz.data.enable_negative_marking) {
		tips.push(
			__('Wrong answers deduct {0} {1}.').format(
				quiz.data.marks_to_cut,
				quiz.data.marks_to_cut == 1 ? __('mark') : __('marks')
			)
		)
	}
	return tips
})

const proctoringRules = computed(() => [
	{
		icon: 'lucide-eye-off',
		title: __('Face must be visible'),
		hint: __('Looking away for too long counts as a violation.'),
	},
	{
		icon: 'lucide-users',
		title: __('One person only'),
		hint: __('Multiple faces in the frame will be flagged.'),
	},
	{
		icon: 'lucide-monitor-x',
		title: __('Stay on this tab'),
		hint: __('Switching tabs or minimizing the window is flagged immediately.'),
	},
	{
		icon: 'lucide-camera-off',
		title: __('Keep camera connected'),
		hint: __('Disconnecting your camera counts as a violation.'),
	},
])

const choiceCorrect = computed(
	() => !showAnswers.some((answer) => answer == 0 || answer == 2)
)

const attemptsExhausted = computed(
	() =>
		!!quiz.data?.max_attempts &&
		(attempts.data?.length ?? 0) >= quiz.data.max_attempts
)

// The server owns the attempt count (#32). When its history says the limit is
// spent and this tab still holds an open, unsubmitted form — a draft restored
// on reopen, or a race with a tab that spent the last attempt — that form is a
// dead end: every submit would come back MaximumAttemptsExceededError. Close
// it, draft included, and let the start card state the limit instead. A
// submission that succeeded keeps its result screen; only the doomed form goes.
watch(attemptsExhausted, (exhausted) => {
	if (!exhausted || quizSubmission.data) return
	if (activeQuestion.value <= 0) return
	stopTimer()
	try {
		localStorage.removeItem(draftKey())
	} catch {
		// A storage that refuses changes nothing here: the form is closing
		// regardless, and the watcher catches the next restore too.
	}
	resetQuiz()
})

const { scheduleBlockReason, scheduleBlocked, scheduleMessage } =
	useAssessmentSchedule(() => quiz.data, {
		opensOn: (date) => __('This quiz opens on {0}.').format(date),
		ended: () => __('The schedule for this quiz has ended.'),
	})

watch(scheduleBlockReason, (reason, previous) => {
	// Questions are withheld while blocked; once the window opens, refetch so
	// Start can load real prompts without a full page reload.
	if (previous && !reason && !Object.keys(questionsByName.value).length) {
		quiz.reload()
	}
})

const shuffleArray = <T>(array: T[]): T[] => {
	for (let i = array.length - 1; i > 0; i--) {
		const j = Math.floor(Math.random() * (i + 1))
		;[array[i], array[j]] = [array[j], array[i]]
	}
	return array
}

const attempts = createResource<QuizAttempt[]>({
	url: 'lms.lms.quiz_history.my_attempts',
	makeParams: () => ({ quiz: quiz.data?.name }),
	transform(data: QuizAttempt[]) {
		data.forEach((submission, index) => {
			submission.creation = timeAgo(submission.creation)
			submission.idx = submission.attempt_number ?? index + 1
		})
	},
})

// --- Retake credit (#32) ----------------------------------------------------
// The questions this learner has already credited on this quiz, across
// earlier attempts. A retake offers only what was never credited; the
// credited answers ride into the new attempt's score on the server, which
// remains the arbiter even if this list is stale. An author preview renders
// the quiz as shipped and ignores the author's own credits.
const creditedQuestions = createResource<string[]>({
	url: 'lms.lms.doctype.lms_quiz.lms_quiz.get_quiz_credited_questions',
	makeParams() {
		return { quiz: props.quizName }
	},
	auto: true,
})

const creditedQuestionNames = computed<Set<string>>(
	() => new Set(creditedQuestions.data || [])
)

// --- F03 / round 7: the last attempt's saved composition ---------------------
// On a reload of a fully credited quiz the retake pool is empty; the header
// must describe the LAST attempt as it was actually sat (a series of partial
// retakes covers fewer questions each round), not the quiz total. The
// snapshot comes from the newest submission's saved result rows.
const lastAttemptTypes = ref<string[]>([])

const resolveLastAttemptTypes = async () => {
	if (!quiz.data?.name || !user.data?.name || lastAttemptTypes.value.length) return
	try {
		// Independent of the attempts resource: that one loads only for
		// attempt-LIMITED quizzes, and the reload scenario is exactly an
		// unlimited quiz that was fully credited.
		//
		// The OFFERED POOL of the newest attempt is the header's truth
		// (round 8): its saved result rows also carry the credited answers
		// of earlier attempts, so the rows alone would describe the whole
		// cumulative coverage instead of the last retake as it was sat.
		const submissions = await call('frappe.client.get_list', {
			doctype: 'LMS Quiz Submission',
			filters: { member: user.data.name, quiz: quiz.data.name },
			fields: ['name', 'question_pool'],
			order_by: 'creation desc',
			limit_page_length: 1,
		})
		const newest = submissions?.[0]
		const pool = newest?.question_pool
		if (typeof pool === 'string' && pool.trim()) {
			const names = JSON.parse(pool)
			const types = (Array.isArray(names) ? names : [])
				.map((name) => questionsByName.value[name]?.type)
				.filter(Boolean)
			if (types.length) {
				lastAttemptTypes.value = types
				return
			}
		}
		// Pre-pool submissions (or pool-less clients): the result rows are
		// the best surviving witness of the attempt's coverage.
		if (!newest?.name) return
		const rows = await call('frappe.client.get_list', {
			doctype: 'LMS Quiz Result',
			filters: { parenttype: 'LMS Quiz Submission', parent: newest.name },
			fields: ['question_type'],
			limit_page_length: 0,
		})
		if (Array.isArray(rows) && rows.length) {
			lastAttemptTypes.value = rows.map((row) => row.question_type).filter(Boolean)
		}
	} catch {
		// A failed lookup falls back to the offered-pool wording.
	}
}

watch(
	() => [quiz.data?.name, creditedQuestionNames.value.size, questions.value.length] as const,
	([name, credits, pool]) => {
		if (name && credits > 0 && pool === 0) void resolveLastAttemptTypes()
	},
	{ immediate: true }
)


// Every current question already credited: the retake has nothing to ask.
// Distinct from an empty quiz, which keeps its own "no questions" wording.
const allQuestionsCredited = computed(() => {
	if (props.preview) return false
	const rawCount = Array.isArray(quiz.data?.questions)
		? quiz.data!.questions!.length
		: 0
	return (
		rawCount > 0 &&
		creditedQuestionNames.value.size > 0 &&
		questions.value.length === 0
	)
})

// Credits land after the quiz (two requests): rebuild the offered pool
// around them, and drop a restored draft's answers for questions this
// retake no longer asks. Mid-attempt the attempt stands as drawn — the
// server's merge still protects the score — so the shuffle the learner is
// sitting is not rewritten under them.
watch(
	() => creditedQuestions.data,
	() => {
		if (!quiz.data) return
		if (activeQuestion.value > 0 && !quizSubmission.data) return
		populateQuestions()
		const valid = new Set(questions.value.map((row) => row.question))
		savedAnswers.value = savedAnswers.value.filter((answer) =>
			valid.has(answer.question_name)
		)
		attemptedQuestions.value = questions.value.flatMap((q, index) =>
			savedAnswers.value.some((answer) => answer.question_name === q.question)
				? [index + 1]
				: []
		)
	}
)

// --- Per-attempt report from the history table (#27) -----------------------
// The table lists the current user's own submissions only (member filter),
// so every Report action opens the caller's own attempt.
const reportAttempt = ref<QuizAttempt | null>(null)

const openAttemptReport = (attempt: QuizAttempt): void => {
	reportAttempt.value = attempt
}

// B11/C05: the addressed attempt (the homework checklist's proof link). The
// lookup is by name only -- read permissions are the server's business, and a
// teacher following the link must find the STUDENT's submission, which a
// current-user member filter would always hide. When nothing readable comes
// back, the modal still mounts on a minimal stub so its own permission-checked
// document load shows the standard error/retry UI instead of silently landing
// on the plain quiz page.
watch(
	() => props.reportSubmission,
	(submission) => {
		if (!submission) return
		call<QuizAttempt[]>('frappe.client.get_list', {
			doctype: 'LMS Quiz Submission',
			filters: {
				name: submission,
			},
			fields: [
				'name',
				'creation',
				'score',
				'score_out_of',
				'percentage',
				'passing_percentage',
			],
		})
			.then((rows) => {
				reportAttempt.value = rows?.length
					? rows[0]
					: ({ name: submission } as QuizAttempt)
			})
			.catch(() => {
				reportAttempt.value = { name: submission } as QuizAttempt
			})
	},
	{ immediate: true }
)

// Correct answers in the report (owner decision #1088): staff always; the
// attempt owner — which every listed row is — only when the quiz's «Show
// Answers» checkbox is on. The server re-validates both branches on every
// call; this only keeps the client from requesting keys it would be denied.
const reportShowsCorrectAnswers = computed(
	() =>
		!!user.data?.is_instructor ||
		!!user.data?.is_moderator ||
		!!user.data?.is_system_manager ||
		!!quiz.data?.show_answers
)

// --- Question dot verdicts -------------------------------------------------
// During an attempt the dots track the learner's own checked answers. With
// show_answers off, the dots stay plain navigation and never colour; the
// per-question verdicts live in the report modal opened from the history
// table, never on the result screen (#1102/#1103).
type DotState = 'active' | 'attempted' | 'untouched' | 'correct' | 'wrong'

const dotStateClass: Record<DotState, string> = {
	active: 'lms-dot-active',
	attempted: 'lms-dot-attempted',
	untouched: 'lms-dot-untouched',
	correct: 'bg-surface-green-6 text-ink-green-1',
	wrong: 'bg-surface-red-6 text-ink-red-1',
}

// A question the learner has checked is green only when every option it
// touched came back correct; any wrong or partial slot marks it red. A
// restored-draft array of only undefined slots counts as no verdict.
const liveDotVerdict = (index: number): AnswerVerdict | undefined => {
	if (!quiz.data?.show_answers) return undefined
	const verdicts = checkedVerdicts.value[questions.value[index - 1]?.question]
	if (!verdicts?.length) return undefined
	if (
		!verdicts.some((verdict) => verdict === 0 || verdict === 1 || verdict === 2)
	)
		return undefined
	return verdicts.some((verdict) => verdict == 0 || verdict == 2) ? 0 : 1
}

const dotState = (
	index: number,
	verdict: AnswerVerdict | undefined
): DotState => {
	if (verdict !== undefined) return verdict === 1 ? 'correct' : 'wrong'
	if (activeQuestion.value == index) return 'active'
	return attemptedQuestions.value.includes(index) ? 'attempted' : 'untouched'
}

// The label carries the verdict in words, so the colour is never the only cue.
const dotLabel = (index: number, verdict: AnswerVerdict | undefined): string =>
	verdict === undefined
		? __('Question {0}').format(index)
		: __('Question {0}: {1}').format(
				index,
				verdict === 1 ? __('Correct') : __('Incorrect')
		  )

const buildDots = (verdictFor: (index: number) => AnswerVerdict | undefined) =>
	questions.value.map((_row, index) => {
		const verdict = verdictFor(index + 1)
		return {
			number: index + 1,
			state: dotState(index + 1, verdict),
			label: dotLabel(index + 1, verdict),
		}
	})

const attemptDots = computed(() => buildDots(liveDotVerdict))

// --- Result screen (#1102/#1103 item 2) ------------------------------------
// No per-question report is rendered automatically after a submission or on
// the exhausted-attempts card: the owner decision is explicit — reports open
// only from the «Report» action of a history-table row, which mounts the
// per-attempt modal. The result screen keeps the overall score line and the
// pending-review notice below; the mechanics (score, retry, history) are
// unchanged.

// --- Card #47: the two parts of a two-part test -------------------------------
// The quiz's own composition decides every two-part surface: the composition
// block on the start card, the solution-files pane during the attempt, the
// submit dialog's summary and the result screen's review chip. A quiz with
// no open-answer question shows none of them - it behaves exactly as before.
const quizHasOpenQuestions = computed(() =>
	(quiz.data?.questions || []).some(
		(row: QuizQuestionRow) =>
			questionsByName.value[row.question]?.type == 'Open Ended'
	)
)

const partCounts = computed(() => {
	let auto = 0
	let open = 0
	for (const row of quiz.data?.questions || []) {
		if (questionsByName.value[row.question]?.type == 'Open Ended') open += 1
		else auto += 1
	}
	return { auto, open }
})

// The submit dialog's per-part answered counts, over THIS attempt's offered
// pool (a retake asks only the never-credited questions). A written-solution
// task is answered by the submission's file bundle, not per-question, so only
// its total is quoted.
const partAttemptCounts = computed(() => {
	let autoTotal = 0
	let autoAnswered = 0
	let openTotal = 0
	questions.value.forEach((row, index) => {
		const isOpen =
			questionsByName.value[row.question]?.type == 'Open Ended'
		const answered = attemptedQuestions.value.includes(index + 1)
		if (isOpen) openTotal += 1
		else {
			autoTotal += 1
			if (answered) autoAnswered += 1
		}
	})
	return { autoTotal, autoAnswered, openTotal }
})

// The staged bundle's live shape, fed by the file pane's state events; the
// submit dialog quotes its row count.
const fileBusy = ref(false)
let waitingForFiles: SubmissionReason | undefined
watch(fileBusy, busy => {
	if (busy || !waitingForFiles) return
	const reason = waitingForFiles
	waitingForFiles = undefined
	submitQuiz(reason)
})
const draftFilesState = ref<{ rows?: unknown[] } | null>(null)
const draftFilesCount = computed(() => draftFilesState.value?.rows?.length ?? 0)

// The review state of the attempt whose result is on screen. The submit
// response carries the server's verdict; the fallback keeps older clients
// honest. Null for a quiz that never awaited a teacher.
const resultReviewStatus = computed<QuizReviewStatus | null>(() => {
	if (!quizSubmission.data || !quizHasOpenQuestions.value) return null
	const status = quizSubmission.data.review_status
	if (status === 'pending_review' || status === 'final') return status
	return quizSubmission.data.is_open_ended ? 'pending_review' : 'final'
})

const quizSubmission = createResource<QuizSubmissionResult>({
	url: 'lms.lms.doctype.lms_quiz.lms_quiz.submit_quiz',
	makeParams(values?: {
		violation_count?: number
		submission_reason?: SubmissionReason
	}) {
		return {
			quiz: quiz.data?.name,
			results: JSON.stringify(savedAnswers.value),
			violation_count: values?.violation_count ?? violationCount.value,
			submission_reason: values?.submission_reason ?? 'manual',
			violation_events: serialiseViolationLog(),
			// The questions this attempt was offered, answered or not (#32):
			// the server sizes the attempt's denominator by them, so an offered
			// question the learner skipped still counts against the score.
			question_pool: JSON.stringify(questions.value.map((row) => row.question)),
		}
	},
})

// Mirror the previous createResource shape ({ data: ... }) so existing
// template refs (questionDetails.data.option_X, etc.) keep working. We
// just pull the row from the pre-fetched map instead of an API call.
const questionDetails = reactive<{ data: QuizQuestionDetails | null }>({
	data: null,
})

watch(activeQuestion, (value) => {
	if (value <= 0) return
	// Read from the local `questions` array. That's the shuffled / limited
	// copy populateQuestions built. `quiz.data.questions` is the raw,
	// un-shuffled list and can be a different length when limit_questions_to
	// is set.
	const row = questions.value[value - 1]
	if (!row?.question) return
	currentQuestion.value = row.question
	questionDetails.data = questionsByName.value[currentQuestion.value] || null
	loadSavedAnswers()
	saveDraft()
})

const switchQuestion = (questionNumber: number): void => {
	if (questionNumber < 1 || questionNumber > questions.value.length) return
	saveCurrentAnswer()
	clearQuestionAnswer()
	activeQuestion.value = questionNumber
}

const loadSavedAnswers = (): void => {
	clearQuestionAnswer()
	restoringAnswer = true
	const details = questionDetails.data
	const quizData = savedAnswers.value
	if (quizData && details) {
		const localQuestion = quizData.find(
			(q) => q.question_name == currentQuestion.value
		)
		if (localQuestion) {
			const localAnswers = localQuestion.answer
			if (localAnswers.length) {
				if (details.type == 'Choices') {
					localAnswers.forEach((answer) => {
						for (let i = 1; i <= MAX_OPTIONS; i++) {
							if (details[`option_${i}`] == answer) {
								selectedOptions.value[i - 1] = 1
							}
						}
					})
				} else {
					possibleAnswer.value = localAnswers[0] ?? null
				}
			}
		}
	}
	// Re-apply the checked verdict for this question (or clear a verdict that
	// belongs to the question we just left). Without this, a checked answer
	// unlocks after a reload or a Previous jump and can be answered again.
	showAnswers.length = 0
	const verdict = checkedVerdicts.value[currentQuestion.value]
	if (verdict?.length) showAnswers.push(...verdict)
	restoringAnswer = false
}

watch(
	() => props.quizName,
	(newName) => {
		if (newName) {
			// The lesson-level quiz is not keyed at its mount site, so moving
			// between two lessons that both carry a quiz reuses this instance
			// instead of remounting it. Reloading alone leaves the previous
			// quiz's answers, flagged questions and submission on screen.
			if (activeQuestion.value > 0 && !quizSubmission.data) saveCurrentAnswer()
			stopTimer()
			resetQuiz()
			// Only on a genuine quiz switch, never from resetQuiz() itself — that is
			// also the retake action's handler, and nulling attempts there leaves the
			// start card with neither a Start button nor the exceeded-attempts
			// message, both of which read attempts.data?.length.
			attempts.reset()
			// The credits belong to the quiz being left; reload or the retake
			// would filter by another quiz's credited set (#32).
			creditedQuestions.reset()
			creditedQuestions.reload()
			// A submission already in flight is NOT aborted: the POST has reached the
			// server and the attempt is spent either way, so cancelling the client
			// would only hide the result. It is ignored instead, by submittedQuiz.
			quiz.reload()
		}
	}
)

const startQuiz = () => {
	if (scheduleBlocked.value) return
	// The server counts attempts and refuses past the limit; the local gate
	// keeps the form from opening onto a submit the server would reject (#32).
	if (attemptsExhausted.value) return
	if (!quiz.data) return
	if (quizSubmission.data) quizSubmission.reset()
	savedAnswers.value = []
	checkedVerdicts.value = {}
	attemptedQuestions.value = []
	reviewQuestions.value = []
	deadline.value = quiz.data.duration
		? Date.now() + quiz.data.duration * 60 * 1000
		: null
	activeQuestion.value = 1
	saveDraft()
	// Neither in an author preview. Nothing may be submitted there, so a countdown
	// would reach zero with no way to end the attempt and the camera would stay on
	// with it, and a violation cap would do the same.
	if (props.preview) return
	if (quiz.data.duration) startTimer()
	if (quiz.data.enable_proctoring) proctoringActive.value = true
}

// The stored log, read back after submitting. It is the same rows an instructor
// sees, and unlike the client's own list it carries the camera stills as file URLs
// rather than data: URIs.
const storedViolationLog = createResource<StoredViolationRow[]>({
	url: 'lms.lms.doctype.lms_quiz.lms_quiz.get_quiz_violation_logs',
	makeParams() {
		return { submission: quizSubmission.data?.submission }
	},
})

// The summary's heading receives focus once the result screen appears, so
// screen readers announce it rather than staying on the submitted quiz.
const summaryHeading = ref<HTMLElement | null>(null)

watch(
	() => quizSubmission.data?.submission,
	(submission) => {
		if (!submission) return
		storedViolationLog.fetch()
		// No graded-row fetch here anymore (#1102/#1103 item 2): the result
		// screen shows only the overall outcome; the per-question report is
		// the modal the learner opens from the history table's Report action.
		nextTick(() => summaryHeading.value?.focus())
	}
)

// Prefer the stored log once it lands. Before that — and during the quiz itself,
// where there is no submission to read — the client's own list stands in, so the
// activity table is never empty while events are happening.
const summaryLog = computed<ViolationEvent[]>(() =>
	storedViolationLog.data?.length
		? storedViolationLog.data.map((row: StoredViolationRow) => ({
				eventType: row.event_type,
				severity: row.severity,
				timestamp: row.timestamp,
				frame: row.frame,
		  }))
		: violationLog.value
)

const violationEventLabels: Record<string, string> = {
	tab_switch: __('Tab switch'),
	no_face: __('Face not visible'),
	multiple_faces: __('Multiple faces'),
	focus_loss: __('Window focus lost'),
	camera_disconnect: __('Camera disconnected'),
}

const handleViolation = (
	eventType: string,
	frame: string | null = null
): void => {
	if (submissionReason.value || quizSubmission.loading || quizSubmission.data)
		return
	violationCount.value++
	violationLog.value.unshift({
		eventType,
		severity: 'violation',
		timestamp: new Date().toISOString(),
		frame,
	})
	const remaining = (quiz.data?.max_violations ?? 0) - violationCount.value
	if (remaining <= 0) {
		submitQuiz('max_violations')
	} else {
		const label = violationEventLabels[eventType] || __('Proctoring violation')
		toast.warning(label + '. ' + __('Remaining: {0}').format(remaining))
	}
}

const handleWarning = (
	eventType: string,
	frame: string | null = null
): void => {
	// Deduplicate consecutive warnings of the same type
	if (
		violationLog.value[0]?.eventType === eventType &&
		violationLog.value[0]?.severity === 'warning'
	)
		return
	violationLog.value.unshift({
		eventType,
		severity: 'warning',
		timestamp: new Date().toISOString(),
		frame,
	})
}

const markAnswer = (index: number): void => {
	if (!questionDetails.data?.multiple)
		selectedOptions.value.splice(
			0,
			selectedOptions.value.length,
			...Array(MAX_OPTIONS).fill(0)
		)
	selectedOptions.value[index - 1] = selectedOptions.value[index - 1] ? 0 : 1
	saveCurrentAnswer()
}

// Keep open-ended drafts in sync the moment they are typed, not on submit:
// the quiz no longer auto-submits on unload, so this is the only chance an
// unsaved textarea has of surviving a reload.
watch(
	possibleAnswer,
	() => {
		if (!restoringAnswer && activeQuestion.value > 0) saveCurrentAnswer()
	},
	{ flush: 'sync' }
)

const getAnswers = (): Answer[] => {
	const answers: Answer[] = []
	const details = questionDetails.data
	if (!details) return answers
	if (details.type == 'Choices') {
		selectedOptions.value.forEach((value, index) => {
			if (value) answers.push(details[`option_${index + 1}`])
		})
	} else if (details.type == 'User Input') {
		answers.push(possibleAnswer.value)
	}
	// Open Ended (#1902) has no free-text field any more: the response is the
	// submission's single file bundle, so the question contributes no answer.

	return answers
}

const checkAnswer = (): void => {
	const answers = getAnswers()
	const details = questionDetails.data
	if (!quiz.data || !details) return
	if (!answers.length) {
		toast.warning(__('Please select an option'))
		return
	}

	createResource({
		url: 'lms.lms.doctype.lms_quiz.lms_quiz.check_answer',
		params: {
			quiz: quiz.data.name,
			question: currentQuestion.value,
			question_type: details.type,
			answers: JSON.stringify(answers),
		},
		auto: true,
		onSuccess(data: AnswerVerdict[] | AnswerVerdict) {
			if (details.type == 'Choices' && Array.isArray(data)) {
				selectedOptions.value.forEach((option, index) => {
					if (option) {
						showAnswers[index] = data[index]
					} else if (data[index] == 2) {
						showAnswers[index] = 2
					} else {
						showAnswers[index] = undefined
					}
				})
			} else if (!Array.isArray(data)) {
				showAnswers.push(data)
			}
			checkedVerdicts.value[currentQuestion.value] = [...showAnswers]
			saveCurrentAnswer()
			if (!quiz.data?.show_answers) {
				resetQuestion()
			}
		},
	})
}

// --- Tutor customization: per-device draft persistence ---------------------
// The draft stores everything needed to resume: question order (so a shuffled
// quiz restores in the same order), answers, the active question, review flags
// and the deadline. Drafts are keyed per user per quiz, cleared on submit.
const draftKey = () =>
	`lms-quiz-draft:${user.data?.name || 'Guest'}:${quiz.data?.name}`

let draftTimer: ReturnType<typeof setTimeout> | undefined
let pendingDraft: Record<string, unknown> | null = null
let draftSyncing = false
async function syncDraft() {
	if (draftSyncing || !pendingDraft) return
	const payload = pendingDraft
	pendingDraft = null
	draftSyncing = true
	try {
		await call('lms.lms.quiz_history.sync_draft', payload)
	} catch {
		// Network loss must never prevent local resume or submission.
	} finally {
		draftSyncing = false
		if (pendingDraft) syncDraft()
	}
}
onUnmounted(() => {
	clearTimeout(draftTimer)
	syncDraft()
})
const saveDraft = () => {
	if (props.preview) return
	if (!quiz.data || activeQuestion.value < 1 || quizSubmission.data) return
	if (quiz.data.homework_draft_version != null && currentQuestion.value) {
		pendingDraft = {
			quiz: quiz.data.name,
			version: quiz.data.homework_draft_version,
			questions: questions.value.map(q => q.question),
			current: currentQuestion.value,
			answers: savedAnswers.value.map(a => ({question_name:a.question_name,answer:a.answer.filter(v => typeof v === "string")})),
		}
		clearTimeout(draftTimer)
		draftTimer = setTimeout(syncDraft, 700)
	}
	try {
		localStorage.setItem(
			draftKey(),
			JSON.stringify({
				version: 2,
				questions: questions.value.map((q) => q.question),
				answers: savedAnswers.value,
				activeQuestion: currentQuestion.value,
				reviewQuestions: reviewQuestions.value.map(
					(index) => questions.value[index - 1]?.question
				),
				// undefined verdict slots survive JSON as null; restoreDraft
				// normalises them back.
				verdicts: checkedVerdicts.value,
				deadline: deadline.value,
			})
		)
	} catch {
		// Quota errors are expected in private windows; the quiz stays usable
		// without persistence rather than failing the interaction.
	}
}

const saveCurrentAnswer = () => {
	if (!quiz.data || !currentQuestion.value || activeQuestion.value < 1) return
	const answers = getAnswers()
	const hasAnswer = answers.some(
		(answer) => typeof answer === 'string' && answer.trim() !== ''
	)
	savedAnswers.value = savedAnswers.value.filter(
		(q) => q.question_name !== currentQuestion.value
	)
	if (hasAnswer) {
		savedAnswers.value.push({
			question_name: currentQuestion.value,
			answer: answers,
		})
	}
	attemptedQuestions.value = questions.value.flatMap((q, index) =>
		savedAnswers.value.some((answer) => answer.question_name === q.question)
			? [index + 1]
			: []
	)
	saveDraft()
}

const restoreDraft = () => {
	if (!quiz.data) return
	let draft
	try {
		draft = JSON.parse(localStorage.getItem(draftKey()) ?? 'null')
	} catch {
		return
	}
	if (
		(draft?.version !== 1 && draft?.version !== 2) ||
		!Array.isArray(draft.questions)
	)
		return
	const byName = new Map(questions.value.map((row) => [row.question, row]))
	if (
		draft.questions.length === questions.value.length &&
		draft.questions.every((name) => byName.has(name))
	) {
		questions.value = draft.questions.map((name) => byName.get(name))
	}
	const validNames = new Set(questions.value.map((q) => q.question))
	savedAnswers.value = Array.isArray(draft.answers)
		? draft.answers.filter(
				(answer) =>
					validNames.has(answer?.question_name) &&
					Array.isArray(answer.answer) &&
					answer.answer.every((value) => typeof value === 'string')
		  )
		: []
	attemptedQuestions.value = questions.value.flatMap((q, index) =>
		savedAnswers.value.some((answer) => answer.question_name === q.question)
			? [index + 1]
			: []
	)
	reviewQuestions.value = Array.isArray(draft.reviewQuestions)
		? draft.reviewQuestions.flatMap((name) => {
				const index = questions.value.findIndex((q) => q.question === name)
				return index < 0 ? [] : [index + 1]
		  })
		: []
	checkedVerdicts.value = Object.fromEntries(
		Object.entries(draft.verdicts ?? {}).flatMap(([name, verdict]) => {
			if (!validNames.has(name) || !Array.isArray(verdict)) return []
			const normalised = verdict.map((value) =>
				value === 0 || value === 1 || value === 2 ? value : undefined
			)
			return [[name, normalised]]
		})
	)
	deadline.value =
		quiz.data.duration && Number.isFinite(draft.deadline)
			? draft.deadline
			: null
	const index = questions.value.findIndex(
		(q) => q.question === draft.activeQuestion
	)
	activeQuestion.value = index < 0 ? 1 : index + 1
	if (quiz.data.duration) {
		if (!deadline.value)
			deadline.value = Date.now() + quiz.data.duration * 60 * 1000
		startTimer()
	}
}
// ---------------------------------------------------------------------------

const nextQuestion = (): void => {
	if (!quiz.data?.show_answers) return
	resetQuestion()
}

const resetQuestion = () => {
	// Compare against the local `questions` array. `quiz.data.questions` is
	// the raw list and can be longer than what populateQuestions trimmed via
	// limit_questions_to.
	if (activeQuestion.value == questions.value.length) return
	clearQuestionAnswer()
	activeQuestion.value = activeQuestion.value + 1
	showAnswers.length = 0
}

// Clear without advancing: switching to a question repopulates its saved
// answer via loadSavedAnswers, which itself runs under restoringAnswer so
// the sync watcher does not treat the restore as a new edit.
const clearQuestionAnswer = () => {
	restoringAnswer = true
	selectedOptions.value.splice(
		0,
		selectedOptions.value.length,
		...Array(MAX_OPTIONS).fill(0)
	)
	possibleAnswer.value = null
	restoringAnswer = false
}

const submitQuiz = (reason: SubmissionReason = 'manual'): void => {
	if (submitTimeout || quizSubmission.loading || quizSubmission.data) return
	submissionReason.value = reason
	if (!quiz.data?.show_answers) {
		saveCurrentAnswer()
		submitTimeout = setTimeout(() => {
			submitTimeout = undefined
			createSubmission(reason)
		}, 500)
		return
	}
	createSubmission(reason)
}

const createSubmission = (reason: SubmissionReason = 'manual'): void => {
	if (props.preview) return
	if (fileBusy.value) {
		waitingForFiles = reason
		return
	}
	// Which quiz this submission belongs to. The component is reused across
	// lessons, so by the time the response lands props.quizName may have moved
	// on — and markLessonProgress() reads window.location.pathname at that
	// moment, which would credit whatever lesson is open by then.
	const submittedQuiz = props.quizName
	const submittedDraftKey = draftKey()
	quizSubmission.submit(
		{
			violation_count: violationCount.value,
			submission_reason: reason,
		},
		{
			onSuccess(data: QuizSubmissionResult) {
				proctoringActive.value = false
				try {
					localStorage.removeItem(submittedDraftKey)
				} catch {}
				if (props.quizName !== submittedQuiz) return
				clearTimeout(draftTimer)
				pendingDraft = null
				if (quiz.data?.homework_draft_version != null) quiz.data.homework_draft_version++
				const result = data ?? quizSubmission.data
				// Pending written answers have no final verdict yet. The server's
				// pass flag applies this quiz's configured threshold without rounding.
				if (
					result &&
					!result.is_open_ended &&
					typeof result.pass === 'boolean'
				) {
					window.dispatchEvent(
						new CustomEvent('lms:quiz-result', {
							detail: { passed: result.pass },
						})
					)
				}
				markLessonProgress()
				if (quiz.data?.max_attempts || quiz.data?.show_submission_history) attempts.reload()
				// The attempt just spent may have credited answers; refetch so a
				// retake offered from here asks only what remains (#32).
				if (!props.preview) creditedQuestions.reload()
				stopTimer()
				// B11: the homework banner refreshes its live progress the moment
				// the attempt is in. Preview submissions fire nothing.
				if (!props.preview) emit('submitted')
			},
			onError(err: FrappeResourceError) {
				const errorTitle = err?.message || ''
				if (errorTitle.includes('MaximumAttemptsExceededError')) {
					const errorMessage = err.messages?.[0] || err.message
					toast.error(__(errorMessage))
					// The server refused the submit: the attempt count is spent,
					// whatever this tab's form still shows (another tab usually
					// spent it). End the local attempt, take the server's count
					// and history back, and let the start card state the limit —
					// no reload, and no form left open to resubmit (#32).
					stopTimer()
					try {
						localStorage.removeItem(submittedDraftKey)
					} catch {}
					resetQuiz()
					if (quiz.data?.max_attempts || quiz.data?.show_submission_history) attempts.reload()
				} else {
					// Never re-submit automatically here. A failure can land after the
					// server already created the submission — or its response can simply
					// be lost — and a second POST would spend another attempt and record
					// a duplicate. Saving the violation log is best effort on the server,
					// so it can no longer be the thing that fails a submission; anything
					// reaching this branch is worth showing to the learner instead.
					toast.error(
						__(
							err?.messages?.[0] ||
								'Could not submit the quiz. Please try again.'
						)
					)
				}
			},
		}
	)
}

const resetQuiz = () => {
	stopTimer()
	activeQuestion.value = 0
	clearQuestionAnswer()
	currentQuestion.value = ''
	questionDetails.data = null
	showAnswers.length = 0
	attemptedQuestions.value = []
	reviewQuestions.value = []
	savedAnswers.value = []
	checkedVerdicts.value = {}
	deadline.value = null
	quizSubmission.reset()
	violationCount.value = 0
	proctoringActive.value = false
	cameraReady.value = false
	violationLog.value = []
	submissionReason.value = ''
	draftFilesState.value = null
	populateQuestions()
	setupTimer()
}

const getInstructions = (question: QuizQuestionDetails): string => {
	if (question.type == 'Choices')
		if (question.multiple) return __('Choose all answers that apply')
		else return __('Choose one answer')
	else return __('Type your answer')
}

const handleSubmitClick = (): void => {
	if (!quiz.data?.show_answers) {
		recordCurrentAttempt()
		showSubmissionConfirmation.value = true
	} else {
		submitQuiz()
	}
}

const recordCurrentAttempt = () => {
	saveCurrentAnswer()
}

const markForReview = (checked: boolean, questionNumber: number): void => {
	if (checked) {
		if (!reviewQuestions.value.includes(questionNumber)) {
			reviewQuestions.value.push(questionNumber)
		}
	} else {
		reviewQuestions.value = reviewQuestions.value.filter(
			(num) => num !== questionNumber
		)
	}
	saveDraft()
}

const getSubmissionColumns = () => {
	return [
		{
			label: __('No.'),
			key: 'idx',
			width: 1,
		},
		{
			label: __('Date'),
			key: 'creation',
			width: 2,
		},
		{
			label: __('Score'),
			key: 'score',
			align: 'left',
			width: 1,
		},
		{
			label: __('Score out of'),
			key: 'score_out_of',
			align: 'left',
			width: 1,
		},
		{
			label: __('Percentage'),
			key: 'percentage',
			align: 'left',
			width: 1,
		},
		// #27: the row action that opens this attempt's report modal. An
		// actions column renders outside the shrinking text cells — on the
		// phone cards ResponsiveListView parks it beside the row — and carries
		// no value of its own.
		{
			label: __('Report'),
			key: 'report',
			kind: 'actions',
			align: 'right',
			width: 1,
		},
	]
}

const getSubmissionOptions = () => {
	return {
		selectable: false,
		showTooltip: false,
		emptyState: { title: __('No Quiz submissions found') },
	}
}
</script>
