<template>
	<div class="flex h-full flex-col">
		<PageHeader :breadcrumbs="breadcrumbs">
			<template #actions>
				<Button
					v-if="
						detail.data?.viewer_is_student &&
						!detail.data?.cancelled &&
						detail.data?.continue_target &&
						['To Do', 'In Progress'].includes(detail.data?.status)
					"
					variant="solid"
					:disabled="!detail.data?.continue_target"
					@click="continueWorking"
				>
					{{ __('Continue homework') }}
				</Button>
				<template
					v-if="detail.data?.viewer_can_teach && !detail.data?.cancelled"
				>
					<Button
						v-if="detail.data?.status === 'Review'"
						variant="solid"
						data-testid="accept-button"
						@click="accept()"
					>
						{{ __('Accept') }}
					</Button>
					<Button
						v-if="detail.data?.status === 'Review'"
						variant="subtle"
						data-testid="return-button"
						@click="commentDialog = 'return'"
					>
						{{ __('Return for rework') }}
					</Button>
					<Button
						v-if="detail.data?.status === 'Done'"
						variant="subtle"
						data-testid="reopen-button"
						@click="commentDialog = 'reopen'"
					>
						{{ __('Reopen') }}
					</Button>
					<Dropdown :options="teacherMenu">
						<Button variant="ghost" aria-label="Действия с домашней работой">
							<template #icon>
								<span
									class="lucide-more-horizontal size-4"
									aria-hidden="true"
								/>
							</template>
						</Button>
					</Dropdown>
				</template>
			</template>
		</PageHeader>

		<div class="min-h-0 flex-1 overflow-y-auto px-4 pb-8 md:px-6">
			<div v-if="detail.loading && !detail.data" class="py-8 text-sm text-ink-gray-5">
				{{ __('Loading…') }}
			</div>
			<div v-else-if="!detail.data" class="py-8 text-sm text-ink-gray-5">
				{{ __('Not found') }}
			</div>
			<article
				v-else
				class="mx-auto max-w-3xl space-y-5 pt-5"
				data-testid="homework-detail"
			>
				<header class="space-y-2">
					<div class="flex flex-wrap items-center gap-2">
						<h1 class="text-xl font-semibold text-ink-gray-9">
							{{ detail.data.viewer_can_teach ? detail.data.student_name : detail.data.title }}
						</h1>
						<span class="rounded-4 bg-surface-gray-2 px-2 py-1 text-sm text-ink-gray-7">
							{{ statusLabel(detail.data.status) }}
						</span>
						<Button
							v-if="detail.data.viewer_can_teach && !detail.data.cancelled"
							variant="subtle"
							class="sm:ms-auto"
							data-testid="copy-student-link"
							@click="copyStudentLink"
						>
							<template #prefix>
								<span class="size-4" :class="copied ? 'lucide-check' : 'lucide-link'" aria-hidden="true" />
							</template>
							<span aria-live="polite">{{ copied ? __('Link copied') : __('Copy link for student') }}</span>
						</Button>
					</div>
					<h2 v-if="detail.data.viewer_can_teach" class="text-base font-medium text-ink-gray-8">{{ detail.data.title }}</h2>
					<p v-else class="text-sm text-ink-gray-7">
						{{ __('Assigned by {0} on {1}').format(detail.data.teacher_name, siteWallClock(detail.data.assigned_at_iso)) }}
					</p>
					<div class="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-ink-gray-7" data-testid="homework-next-step">
						<span v-if="detail.data.total_requirements" class="inline-flex items-center gap-2 font-medium">
							<progress class="hw-progress h-1.5 w-16" :value="detail.data.completed_requirements"
								:max="detail.data.total_requirements" aria-label="Выполнено заданий" />
							{{ __('{0} of {1} items completed').format(String(detail.data.completed_requirements), String(detail.data.total_requirements)) }}
						</span>
						<span>{{ __('Due') }} {{ formatDueAt(detail.data.due_at_iso) }}</span>
						<span
							v-if="detail.data.overdue"
							class="ml-2 rounded-4 bg-surface-red-2 px-1.5 py-0.5 text-xs text-ink-red-5"
						>
							{{ __('Overdue') }}
						</span>
						<span
							v-if="detail.data.submitted_late"
							class="ml-2 rounded-4 bg-surface-orange-1 px-1.5 py-0.5 text-xs text-ink-orange-5"
						>
							{{ __('Submitted after the deadline') }}
						</span>
						<Button v-if="detail.data.viewer_is_student && !detail.data.cancelled" variant="outline" @click="downloadAssignmentPdf">
							<template #prefix><span class="lucide-download size-4" /></template>{{ __('Download PDF') }}
						</Button>
					</div>
					<p v-if="detail.data.viewer_is_student && !detail.data.cancelled" class="text-sm leading-5 text-ink-gray-7">{{ nextStepHint }}</p>
				</header>

				<component v-if="detail.data.details || materialRows.length" :is="reviewAssignment ? 'details' : 'div'" class="space-y-3">
					<summary v-if="reviewAssignment" class="cursor-pointer text-sm font-medium text-ink-gray-8">Условие и материалы</summary>
					<!-- E05: rich details render as the sanitized HTML they are;
					     a legacy plain-text description keeps its line breaks. -->
					<div
						v-if="detail.data.details && isRichDetails"
						class="hw-details-rich text-base text-ink-gray-8"
						v-safe-html:rich="detail.data.details"
						data-testid="homework-details-rich"
					></div>
					<p
						v-else-if="detail.data.details"
						class="whitespace-pre-line text-base text-ink-gray-8"
					>
						{{ detail.data.details }}
					</p>

					<!-- E05: the teacher's materials frozen into THIS assignment
					     (or the template's current set, before any issue). -->
					<div
						v-if="materialRows.length"
						class="rounded-4 border border-outline-gray-2"
						data-testid="homework-teacher-materials-view"
					>
						<div
							class="flex flex-wrap items-center justify-between gap-2 border-b border-outline-gray-2 px-4 py-2 text-sm text-ink-gray-8"
						>
							{{ __('Teacher materials') }}
							<a
								v-if="!detail.data.cancelled"
								:href="safeUrl('/api/method/lms.lms.homework_attachments.download_material_archive?assignment=' + encodeURIComponent(detail.data.name))"
								class="file-download"
								data-testid="material-archive-download"
								download
							>
								{{ __('Download all (ZIP)') }}
							</a>
						</div>
						<HomeworkPhotos :rows="materialRows" scope="material" />
						<div class="divide-y divide-outline-gray-1">
							<div
								v-for="row in materialRows"
								:key="row.name"
								class="flex items-center gap-2 px-4 py-2"
							>
								<span
									class="lucide-file size-4 shrink-0 text-ink-gray-5"
									aria-hidden="true"
								/>
								<span
									class="min-w-0 flex-1 truncate text-sm text-ink-gray-8"
									:title="row.file_name"
								>
									{{ row.file_name }}
								</span>
								<a
									v-if="row.file_url"
									:href="safeUrl(row.file_url)"
									:download="row.file_name || undefined"
									class="file-download"
									:data-testid="`assignment-material-download-${row.name}`"
								>
									{{ __('Download') }}
								</a>
							</div>
						</div>
					</div>
				</component>

				<div
					v-if="detail.data.cancelled"
					class="rounded-6 border border-outline-gray-2 bg-surface-gray-1 p-3 text-sm text-ink-gray-6"
				>
					{{ __('This homework was recalled by the teacher.') }}
					{{ detail.data.cancellation_reason }}
				</div>

				<HomeworkKeys v-if="reviewAssignment" :key="reviewAssignment"
					doctype="LMS Homework Assignment" :docname="reviewAssignment"
					@busy="keysBusy = $event" @changed="loadReview" />
				<GraderPanel :disabled="keysBusy" :stale="review?.stale" v-if="reviewAssignment" ref="grader" :key="'grader-' + reviewAssignment"
					:assignment="reviewAssignment" :results="reviewRows" @updated="refreshGrading(false)">
					<Button v-if="review?.has_report" variant="outline" size="sm" @click="downloadReview">
						<template #prefix><span class="lucide-download size-4" /></template>
						Скачать проверку
					</Button>
				</GraderPanel>
				<HomeworkAttempts ref="quizAttempts" v-if="reviewAssignment && detail.data.quizzes_total"
					:key="detail.data.name" :assignment="detail.data.name" :reviews="attemptReviews"
					:tests="review?.tests" :file-reviews="fileReviews"
					:live="['To Do','In Progress'].includes(detail.data.status)" @saved="refreshGrading" @changed="loadReview" />
				<section v-if="looseFiles.length" class="space-y-3 rounded-7 border border-outline-gray-2 p-4" data-testid="homework-solution-files">
					<h3 class="text-lg font-semibold">{{ __('Solution files') }}</h3>
					<HomeworkPhotos compact include-documents :rows="looseFiles" scope="solution" :reviews="fileReviews" @saved="refreshGrading" />
				</section>
				<div
					v-if="detail.data.needs_revision"
					class="rounded-6 border border-outline-gray-2 bg-surface-orange-1 p-3 text-sm text-ink-gray-9"
					data-testid="revision-banner"
				>
					<p class="font-medium">{{ __('Needs rework') }}</p>
					<p class="mt-1 whitespace-pre-line">
						{{ detail.data.last_revision_comment }}
					</p>
					<Button
						v-if="detail.data.viewer_is_student && !detail.data.cancelled"
						variant="outline"
						size="sm"
						class="mt-2"
						data-testid="resubmit-button"
						:disabled="
							!allConfirmed ||
							solutionUploading ||
							(detail.data.require_solution && !hasSolutionFile)
						"
						@click="resubmit"
					>
						{{ __('Send for review again') }}
					</Button>
					<p v-if="!allConfirmed" class="mt-1 text-xs">
						{{
							__(
								'Finish the remaining requirements to send it for review again.'
							)
						}}
					</p>
				</div>

				<!-- Checklist grouped by course and chapter (spec 5.3) -->
				<section
					v-for="(chapters, courseName) in groupedRequirements"
					:key="courseName"
					class="space-y-3"
					:data-testid="`checklist-course-${courseName}`"
				>
					<h3
						class="text-sm font-medium uppercase tracking-wide text-ink-gray-5"
					>
						{{ courseTitle(courseName) }}
					</h3>
					<div
						v-for="(rows, chapterTitle) in chapters"
						:key="chapterTitle"
						class="rounded-6 border border-outline-gray-2"
					>
						<p
							v-if="chapterTitle"
							class="border-b border-outline-gray-2 px-4 py-2 text-sm font-medium text-ink-gray-7"
						>
							{{ chapterTitle }}
						</p>
						<div class="divide-y divide-outline-gray-1">
							<div v-for="row in rows" :key="rowKey(row)" class="px-4 py-2">
								<div class="flex flex-wrap items-start gap-3">
									<span
										class="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-4 border"
										:class="stateClass(row)"
										:aria-label="row.state_label"
									>
										<span
											v-if="isDone(row) && !row.folder_empty"
											class="lucide-check size-3.5"
											aria-hidden="true"
										/>
										<span
											v-else-if="row.status === 'Awaiting Grading'"
											class="lucide-hourglass size-3.5"
											aria-hidden="true"
										/>
									</span>
									<span class="min-w-0 flex-1 basis-32">
										<span
											class="block truncate text-sm text-ink-gray-9"
											:title="row.path"
										>
											{{
												row.requirement_type === 'Open Folder'
													? __('Open folder «{0}»').format(row.label)
													: row.label
											}}
										</span>
										<span
											class="block truncate text-xs text-ink-gray-5"
											:title="row.path"
										>
											{{ row.path }}
										</span>
									</span>
									<span
										class="shrink-0 rounded-4 px-1.5 py-0.5 text-xs"
										:class="stateTextClass(row)"
										:data-testid="`folder-progress-${row.folder}`"
									>
										{{
											row.requirement_type === 'Open Folder' && row.image_count
												? __('{0} / {1}').format(
														String(row.opened_count),
														String(row.image_count)
														)
												: row.state_label
										}}
									</span>
									<!-- U02: an exhausted attempt limit is the one reason a
									     stuck card may have that the checklist alone never
									     shows. Teacher-only, with the count and a link to the
									     existing review mechanism; never a limit reset. -->
									<span
										v-if="
											detail.data.viewer_can_teach && row.attempts_exhausted
										"
										class="shrink-0 rounded-4 bg-surface-orange-1 px-1.5 py-0.5 text-xs text-ink-orange-5"
										:data-testid="`attempts-exhausted-${row.quiz}`"
									>
										{{
											__('{0} of {1} attempts used').format(
												String(row.attempts_used ?? 0),
												String(row.attempts_max ?? 0)
											)
										}}
									</span>
									<router-link
										v-if="row.route && row.status !== 'Unavailable' && !(row.quiz && detail.data.viewer_can_teach)"
										:to="rowRoute(row.route)"
										class="shrink-0 text-xs text-ink-gray-5 underline"
										:data-testid="`open-material-${row.lesson || row.quiz}`"
									>
										{{ __('Open') }}
									</router-link>
									<router-link
										v-if="row.quiz && (!detail.data.viewer_can_teach || (row.review_submission && !row.reviews?.length))"
										:to="attemptRoute(row)"
										class="shrink-0 text-xs text-ink-gray-5 underline"
										:data-testid="`attempt-${row.quiz}`"
									>
										{{ attemptLinkLabel(row) }}
									</router-link>
								</div>
								<HomeworkQuizReviews
									v-if="detail.data.viewer_can_teach && row.reviews?.length"
									:reviews="row.reviews"
									:assignment="props.assignmentID"
								/>

									<!-- Task #41 (Sergey #1521): the folder group expands to one
							sub-row per CURRENT image; opening the gallery lightbox on
							exactly that image (also from this deep link) completes it. -->
							<div
								v-if="
								row.requirement_type === 'Open Folder' &&
								(row.images || []).length
							"
								class="mt-1 ms-8 divide-y divide-outline-gray-1 rounded-4 border border-outline-gray-2"
								:data-testid="`folder-images-${row.folder}`"
							>
								<div
									v-for="image in row.images"
									:key="image.name"
									class="flex items-center gap-2 px-2 py-1.5 text-xs"
								>
									<span
										class="mt-0.5 flex size-4 shrink-0 items-center justify-center rounded-4 border"
										:class="
											image.opened
												? 'border-outline-gray-3 bg-surface-green-2 text-ink-green-5'
												: 'border-outline-gray-3 bg-surface-red-1 text-ink-red-5'
										"
										:aria-label="
											image.opened ? __('Done') : __('Not done')
										"
									>
										<span
											v-if="image.opened"
												class="lucide-check size-3"
												aria-hidden="true"
											/>
									</span>
									<router-link
										:to="folderImageRoute(row, image)"
										class="min-w-0 flex-1 truncate text-ink-gray-7 hover:underline"
										:title="image.file_name"
										:data-testid="`folder-image-${image.name}`"
									>
										{{ image.file_name }}
									</router-link>
								</div>
							</div>

						<!-- Spec 5.3.4: the quizzes of a selected lesson are
								expandable sub-rows of that lesson, each with its own
								state and, when passed, the attempt link. -->
								<div
									v-if="!review?.tests?.length && quizzesOf(row).length"
									class="mt-1 ms-8 divide-y divide-outline-gray-1 rounded-4 border border-outline-gray-2"
								>
									<button
										type="button"
										class="flex w-full items-center gap-2 px-2 py-1 text-start text-xs text-ink-gray-6 hover:bg-surface-gray-1"
										:aria-expanded="quizExpanded(rowKey(row))"
										:data-testid="`quiz-toggle-${row.lesson}`"
										@click="toggleQuizzes(rowKey(row))"
									>
										<span
											class="block size-3.5 transition-transform"
											:class="
												quizExpanded(rowKey(row))
													? 'lucide-chevron-down'
													: 'lucide-chevron-right'
											"
										/>
										{{
											__('{0} quizzes').format(String(quizzesOf(row).length))
										}}
									</button>
									<div v-if="quizExpanded(rowKey(row))">
										<div
											v-for="quiz in quizzesOf(row)"
											:key="rowKey(quiz)"
											class="flex flex-wrap items-start gap-3 px-2 py-1.5"
										>
											<span
												class="mt-0.5 flex size-4 shrink-0 items-center justify-center rounded-4 border text-[10px]"
												:class="stateClass(quiz)"
												:aria-label="quiz.state_label"
											>
												<span
													v-if="isDone(quiz)"
													class="lucide-check size-3"
													aria-hidden="true"
												/>
												<span
													v-else-if="quiz.status === 'Awaiting Grading'"
													class="lucide-hourglass size-3"
													aria-hidden="true"
												/>
											</span>
											<span
												class="min-w-0 flex-1 basis-32 truncate text-xs text-ink-gray-7"
												:title="quiz.path"
											>
												{{ quiz.label }}
											</span>
											<span
												class="shrink-0 rounded-4 px-1.5 py-0.5 text-[10px]"
												:class="stateTextClass(quiz)"
											>
												{{ quiz.state_label }}
											</span>
											<router-link
												v-if="quiz.quiz && (!detail.data.viewer_can_teach || (quiz.review_submission && !quiz.reviews?.length))"
												:to="attemptRoute(quiz)"
												class="shrink-0 text-[10px] text-ink-gray-5 underline"
												:data-testid="`attempt-${quiz.quiz}`"
											>
												{{ attemptLinkLabel(quiz) }}
											</router-link>
											<HomeworkQuizReviews
												v-if="detail.data.viewer_can_teach && quiz.reviews?.length"
												:reviews="quiz.reviews"
												:assignment="props.assignmentID"
											/>
										</div>
									</div>
								</div>
							</div>
						</div>
					</div>
				</section>

				<HomeworkSolutionFiles
					v-if="!reviewAssignment || reviewFailed"
					:detail="detail"
					ref="solutionFiles"
					@state="onSolutionState"
					@uploading="solutionUploading = $event"
				/>

				<LearnerCheck
					v-if="detail.data.viewer_is_student && !detail.data.cancelled && detail.data.status !== 'Done'"
					:key="detail.data.name"
					:assignment="detail.data.name"
					:revision="solutionRows.map(row => row.name).join(',')"
					:disabled="solutionUploading"
					@updated="detail.reload()"
				/>

				<!-- E06: a work that must be solved by file never auto-submits.
				     When its materials are done the card sits In Progress,
				     "ready to submit", until the student attaches a solution
				     and presses Send -- the button is disabled (with the
				     reason) until both hold. -->
				<div
					v-if="
						detail.data.viewer_is_student &&
						detail.data.require_solution &&
						detail.data.status === 'In Progress' &&
						!detail.data.needs_revision &&
						!detail.data.cancelled
					"
					class="rounded-6 border border-outline-gray-2 bg-surface-gray-1 p-3 text-sm"
					data-testid="solution-submit-panel"
				>
					<p class="font-medium text-ink-gray-9">
						{{
							allConfirmed
								? hasSolutionFile
									? __('Ready to submit')
									: __('Attach your solution to continue')
								: __('Finish the work first')
						}}
					</p>
					<Button
						variant="solid"
						size="sm"
						class="mt-2"
						data-testid="solution-submit-button"
						:disabled="!allConfirmed || !hasSolutionFile || solutionUploading"
						@click="submitSolution"
					>
						{{ __('Send for review') }}
					</Button>
				</div>

				<details v-if="detail.data.history?.length" class="space-y-2 border-t border-outline-gray-2 pt-4">
					<summary class="cursor-pointer text-sm font-medium text-ink-gray-7">
						{{ __('History') }}
					</summary>
					<ol class="space-y-2">
						<li
							v-for="event in detail.data.history"
							:key="event.name"
							class="rounded-4 border border-outline-gray-2 px-3 py-2 text-sm"
						>
							<p class="text-ink-gray-8">
								<span class="font-medium">{{ event.actor_name }}</span>
								· {{ eventLabel(event.event) }}
								<template v-if="event.from_status || event.to_status">
									({{ statusLabel(event.from_status) }} →
									{{ statusLabel(event.to_status) }})
								</template>
							</p>
							<p class="text-xs text-ink-gray-5">
								{{ dayjs(event.creation).format('DD.MM.YYYY HH:mm') }}
							</p>
							<p
								v-if="event.comment"
								class="mt-1 whitespace-pre-line text-ink-gray-7"
							>
								{{ event.comment }}
							</p>
						</li>
					</ol>
				</details>
			</article>
		</div>

		<Dialog
			v-if="confirmAcceptance"
			v-model:open="confirmAcceptance"
			:title="__('Accept homework anyway?')"
			size="sm"
		>
			<template #default>
				<p class="text-sm text-ink-gray-8">
					{{ __('The homework will be accepted even if steps or files are missing. Progress will be preserved and the student will no longer be able to edit the solution.') }}
				</p>
			</template>
			<template #actions>
				<Button variant="subtle" @click="confirmAcceptance = false">{{ __('Cancel') }}</Button>
				<Button variant="solid" :loading="acting" @click="accept(true)">
					{{ __('Accept anyway') }}
				</Button>
			</template>
		</Dialog>
		<Dialog
			v-if="commentDialog"
			:open="true"
			:title="
				commentDialog === 'return'
					? __('Return for rework')
					: commentDialog === 'reopen'
						? __('Reopen homework')
						: __('Change deadline')
			"
			size="md"
			@update:open="(value) => (value ? null : (commentDialog = ''))"
		>
			<template #default>
				<div class="space-y-3">
					<FormControl
						v-if="commentDialog !== 'deadline'"
						type="textarea"
						v-model="actionComment"
						rows="4"
						:label="__('Comment')"
						:required="true"
					/>
					<FormControl
						v-if="commentDialog === 'deadline'"
						type="number"
						v-model="actionDays"
						:min="1"
						:label="__('For how many days')"
					/>
				</div>
			</template>
			<template #actions>
				<Button variant="subtle" @click="commentDialog = ''">{{
					__('Cancel')
				}}</Button>
				<Button variant="solid" :loading="acting" @click="runCommentAction">
					{{ __('Confirm') }}
				</Button>
			</template>
		</Dialog>

		<Dialog
			v-if="revokeOpen"
			:open="true"
			:title="__('Recall homework')"
			size="md"
			@update:open="(value) => (value ? null : (revokeOpen = false))"
		>
			<template #default>
				<FormControl
					type="textarea"
					v-model="revokeReason"
					rows="3"
					:label="__('Reason')"
					:required="true"
				/>
			</template>
			<template #actions>
				<Button variant="subtle" @click="revokeOpen = false">{{
					__('Cancel')
				}}</Button>
				<Button variant="solid" theme="red" :loading="acting" @click="revoke">
					{{ __('Recall') }}
				</Button>
			</template>
		</Dialog>
	</div>
</template>

<script setup>
// The assignment's own address (spec 5.3): checklist grouped by course and
// chapter, read-only progress states with text labels, the revision comment and
// history, and the role-scoped actions. The student's first open of this page
// starts execution (A15); a teacher's open never does (A14).
import {
	Button,
	Dialog,
	Dropdown,
	FormControl,
	call,
	createResource,
	toast,
} from 'frappe-ui'
import { computed, inject, onMounted, onUnmounted, ref, watch } from 'vue'
import { reviewsByFile, solutionFiles as collectFiles } from '@/utils/solutionReview'
import HomeworkKeys from '@/components/HomeworkKeys.vue'
import LearnerCheck from '@/components/Assessment/LearnerCheck.vue'
import GraderPanel from '@/components/Assessment/GraderPanel.vue'
import HomeworkQuizReviews from '@/components/HomeworkQuizReviews.vue'
import { useRoute, useRouter } from 'vue-router'
import PageHeader from '@/components/Layouts/pages/PageHeader.vue'
import { usePageMeta } from 'frappe-ui'
import HomeworkAttempts from '@/components/HomeworkAttempts.vue'
import HomeworkPhotos from '@/components/HomeworkPhotos.vue'
import HomeworkSolutionFiles from '@/components/HomeworkSolutionFiles.vue'
import { lessonRouteParams } from '@/utils/homeworkSelection'
import { resourceErrorMessage } from '@/utils/resource'
import { formatDueAt, siteWallClock } from '@/utils/dueDate'
import { downloadViaAnchor } from '@/utils/download'
import { copyText } from '@/utils/clipboard'
import { safeUrl } from '@/utils/safeUrl'

import { redirectToLogin } from '@/utils/loginReturn'
const route = useRoute()
const router = useRouter()
const dayjs = inject('$dayjs')
// E01: the guest-vs-signed distinction the login return needs (a guest has
// no user data at all).
const user = inject('$user')

const quizAttempts = ref()
const grader = ref()
const keysBusy = ref(false)
const review = ref()
const reviewFailed = ref(false)
const looseFiles = computed(() => collectFiles(review.value?.loose || []))
const reviewAssignment = computed(() => detail.data?.viewer_can_teach && !detail.data.viewer_is_student && !detail.data.cancelled ? detail.data.name : null)
const attemptReviews = computed(() => {
	const map = {}
	for (const test of review.value?.tests || []) {
		for (const attempt of test.attempts) {
			const items = attempt.items.map(row => ({ ...row, submission: attempt.name }))
			map[attempt.name] = {
				...attempt,
				sheets: collectFiles(attempt.items, attempt.files),
				typed: items.filter(row => row.reason && !row.files.length),
				items,
			}
		}
	}
	return map
})
const reviewRows = computed(() => [
	...(review.value?.loose || []),
	...Object.values(attemptReviews.value).flatMap(a => a.items),
])
const fileReviews = computed(() => {
	const attempts = Object.values(attemptReviews.value)
	return reviewsByFile(
		reviewRows.value,
		attempts.filter(a => a.items.some(row => row.ai_decision)).flatMap(a => a.files)
	)
})
let revision = 0
async function loadReview() {
	const assignment = reviewAssignment.value
	const request = ++revision
	if (!assignment) return
	try {
		const next = await call('lms.lms.quiz_ai.homework.review', { assignment })
		if (request !== revision) return
		review.value = next
		reviewFailed.value = false
	} catch {
		if (request !== revision) return
		reviewFailed.value = !review.value
		toast.error('Не удалось получить результаты проверки')
	}
}
function downloadReview() {
	downloadViaAnchor('/api/method/lms.lms.quiz_ai.homework.download?assignment=' + encodeURIComponent(reviewAssignment.value))
}
function refreshGrading(refreshQueue = true) {
	detail.reload()
	quizAttempts.value?.refresh()
	solutionFiles.value?.reload()
	loadReview()
	if (refreshQueue) grader.value?.load()
}

const props = defineProps({ assignmentID: { type: String, required: true } })

const STATUS_LABELS = {
	'To Do': 'To Do',
	'In Progress': 'In Progress',
	Review: 'Awaiting teacher review',
	Done: 'Homework accepted',
}
const statusLabel = (status) => __(STATUS_LABELS[status] || status || '')
const nextStepHint = computed(() => {
	const data = detail.data
	if (!data) return ''
	if (data.status === 'Done') return __('Accepted by the teacher.')
	if (data.status === 'Review') return __('Your work has been sent to the teacher. Wait for their review.')
	if (data.needs_revision) return __('Read the teacher comment, fix the work and send it for review again.')
	return data.require_solution
		? 'Выполните задания, прикрепите решение и отправьте работу на проверку.'
		: 'Когда вы выполните все задания, работа автоматически уйдёт учителю.'
})

const EVENT_LABELS = {
	assigned: 'Assigned',
	started: 'Started',
	submitted_for_review: 'Sent for review',
	solution_submitted: 'Sent for review',
	accepted: 'Accepted',
	returned_for_revision: 'Returned for rework',
	resubmitted: 'Sent again',
	reopened: 'Reopened',
	deadline_changed: 'Deadline changed',
	revoked: 'Recalled',
	requirement_invalidated: 'Result invalidated',
}
const eventLabel = (event) => __(EVENT_LABELS[event] || event)

const detail = createResource({
	url: 'lms.lms.homework_api.get_homework_assignment',
	makeParams: () => ({ name: props.assignmentID }),
})

// E03: the solution-files panel reloads with the card so a status change
// (review submitted, accepted, returned) flips its editability at once.
const solutionFiles = ref(null)
watch(reviewAssignment, () => {
	review.value = undefined
	reviewFailed.value = false
	loadReview()
})

watch(
	() => detail.data?.status,
	() => {
		if (detail.data?.name) solutionFiles.value?.reload?.()
	}
)

onMounted(async () => {
	// B11: read the card FIRST -- the payload's viewer_is_student is the
	// structured role signal. Only the student's own open starts execution, so a
	// teacher's preview fires no student-only action at all and no suppressed
	// error toast is needed (the old locale-string sniffing is gone). The state
	// the opening produced is read back with a second reload -- a fully
	// pre-credited card arrives already in Review. frappe-ui's `call` returns a
	// real promise; wiring resolve/reject through resource.update() never
	// settles (R01).
	try {
		const payload = await detail.reload()
		if (!payload?.viewer_is_student) return
		await call('lms.lms.homework_api.open_homework', {
			assignment: props.assignmentID,
		})
	} catch (error) {
		// E01: on a guest-access site the router lets a Guest through, but the
		// card itself is never public -- the API refuses. A guest here is
		// offered the login that returns them to exactly this page; a signed-in
		// viewer who merely lacks this card keeps the plain refusal (no data
		// leak, no redirect loop).
		if (!user.data?.name) {
			redirectToLogin()
			return
		}
		toast.error(resourceErrorMessage(error, __('Error')))
		return
	}
	detail.reload()
})

// Spec 5.3.4: a lesson's quizzes render as expandable sub-rows of that lesson,
// so quiz rows with a lesson are pulled out of the flat list here and handed
// back through quizzesOf(). Standalone quizzes (no lesson) stay top-level.
const quizzesOf = (lessonRow) =>
	(detail.data?.requirements || []).filter(
		(row) =>
			lessonRow.lesson && row.requirement_type === 'Pass Quiz' && row.lesson === lessonRow.lesson
	)

const expandedQuizLessons = ref(new Set())
const quizExpanded = (key) => expandedQuizLessons.value.has(key)
const toggleQuizzes = (key) => {
	const next = new Set(expandedQuizLessons.value)
	if (next.has(key)) next.delete(key)
	else next.add(key)
	expandedQuizLessons.value = next
}

const groupedRequirements = computed(() => {
	const groups = {}
	const all = detail.data?.requirements || []
	const nested = new Set(
		all
			.filter((row) => row.requirement_type === 'Pass Quiz' && row.lesson)
			.map(rowKey)
	)
	for (const row of all) {
		if (nested.has(rowKey(row))) continue
		if (row.requirement_type === 'Pass Quiz' && review.value?.tests.some(test => test.quiz === row.quiz)) continue
		const course = row.course || '—'
		const chapter = row.chapter_title || ''
		groups[course] = groups[course] || {}
		groups[course][chapter] = groups[course][chapter] || []
		groups[course][chapter].push(row)
	}
	return groups
})

// R18: the course titles ship with the assignment payload itself -- the
// student's checklist must not depend on the teacher's course list.
const courseTitles = computed(() => detail.data?.course_titles || {})
const courseTitle = (name) => courseTitles.value[name] || name

const isDone = (row) =>
	row.status === 'Completed' || row.status === 'Completed Earlier'
// E05: rich details render sanitized; plain text keeps its line breaks.
const isRichDetails = computed(() =>
	/<[a-z][\s\S]*>/i.test(detail.data?.details || '')
)

// E05: the frozen teacher materials of this assignment -- every row carries
// its private download URL.
const materialRows = computed(() => {
	const rows = detail.data?.materials || []
	return rows.filter(
		(row) => row.role === 'Material' || row.role === 'Detail Image'
	)
})

// E06: the student's current solution files -- the explicit Send waits for
// both the requirements and a file to exist.
const solutionRows = ref([])
const solutionUploading = ref(false)
const hasSolutionFile = computed(() => solutionRows.value.length > 0)
const onSolutionState = (payload) => {
	solutionRows.value = payload?.rows || []
}

const allConfirmed = computed(() => {
	const data = detail.data
	return Boolean(
		data &&
		data.total_requirements > 0 &&
		data.completed_requirements >= data.total_requirements
	)
})
const stateClass = (row) => {
	// D2: an emptied folder is neutral NOW, so the muted presentation wins
	// over any completed-earlier state -- same look as a never-completed
	// emptied folder, never a green "done" styling on a muted note.
	if (row.status === 'Unavailable' || row.folder_empty)
		return 'border-outline-gray-3 bg-surface-gray-2 text-ink-gray-5'
	if (isDone(row))
		return 'border-outline-gray-3 bg-surface-green-2 text-ink-green-5'
	if (row.status === 'Awaiting Grading')
		return 'border-outline-gray-3 bg-surface-orange-1 text-ink-orange-5'
	return 'border-outline-red-2 bg-surface-red-1 text-ink-red-5'
}
const stateTextClass = (row) => {
	if (row.status === 'Unavailable' || row.folder_empty)
		return 'bg-surface-gray-2 text-ink-gray-5'
	if (isDone(row)) return 'bg-surface-green-2 text-ink-green-5'
	if (row.status === 'Awaiting Grading')
		return 'bg-surface-orange-1 text-ink-orange-5'
	return 'bg-surface-red-1 text-ink-red-5'
}
const rowKey = (row) =>
	row.id ||
	[row.requirement_type, row.lesson, row.quiz, row.reference_assignment]
		.filter(Boolean)
		.join(':')

watch(() => detail.data?.requirements, (rows) => {
	if (!detail.data?.viewer_can_teach || !rows) return
	expandedQuizLessons.value = new Set(rows.filter(row =>
		quizzesOf(row).some(quiz => quiz.reviews?.some(review => review.pending))
	).map(rowKey))
}, { immediate: true })

// R18: a detail left open goes stale while the other side works; a controlled
// refetch on visibility/focus keeps it current, with listeners cleaned up.
const refetchIfVisible = () => {
	if (document.visibilityState === 'visible' && detail.data) {
		detail.reload()
		if (reviewAssignment.value) {
			loadReview()
			grader.value?.load()
			solutionFiles.value?.reload()
		}
	}
}
onMounted(() => {
	window.addEventListener('focus', refetchIfVisible)
	document.addEventListener('visibilitychange', refetchIfVisible)
})
onUnmounted(() => {
	window.removeEventListener('focus', refetchIfVisible)
	document.removeEventListener('visibilitychange', refetchIfVisible)
})

const breadcrumbs = computed(() => [
	{ label: __('Homework workspace'), route: { name: 'HomeworkExecution' } },
	{
		label: detail.data?.title || '…',
		route: {
			name: 'HomeworkDetail',
			params: { assignmentID: props.assignmentID },
		},
	},
])

// A checklist row's own link into the real course page (spec 5.3.3), carrying
// the homework context so the way back is right there after opening. Numbers
// are the outline's multi-segment route numbers (task #28: "2-1-3").
const rowRoute = (route) => {
	if (!route) return null
	if (route.type === 'lesson' && route.number) {
		return {
			name: 'Lesson',
			params: {
				courseName: route.course,
				...lessonRouteParams(route.number),
			},
			query: { hw: props.assignmentID },
		}
	}
	if (route.type === 'quiz') {
		return {
			name: 'QuizPage',
			params: { quizID: route.quiz },
			query: { hw: props.assignmentID },
		}
	}
	if (route.type === 'assignment') {
		return {
			name: 'AssignmentSubmission',
			params: { assignmentID: route.assignment, submissionName: 'new' },
			query: { hw: props.assignmentID },
		}
	}
	if (route.type === 'folder' && route.folder) {
		// Task #41: the folder group links into the REAL gallery page (never a
		// copy of the images), carrying the homework context for the way back.
		return {
			name: 'CourseFolder',
			params: { courseName: route.course, folderName: route.folder },
			query: { hw: props.assignmentID },
		}
	}
	return null
}

// Task #41: one image sub-row's deep link into the gallery -- the lightbox
// opens on exactly that image, which records its own completion (#1521).
const folderImageRoute = (row, image) => ({
	name: 'CourseFolder',
	params: {
		courseName: row.route?.course || row.course,
		folderName: row.folder,
	},
	query: { hw: props.assignmentID, image: image.name },
})

// A teacher reviews the best graded attempt or the latest pending attempt.
// Students keep the direct report link for the attempt that earned credit.
const attemptRoute = (row) => {
	if (detail.data.viewer_can_teach) {
		return {
			name: 'QuizSubmission',
			params: { submission: row.review_submission },
			query: { hw: props.assignmentID },
		}
	}
	return {
		name: 'QuizPage',
		params: { quizID: row.quiz },
		query: {
			hw: props.assignmentID,
			...(isDone(row) && row.proof_name ? { submission: row.proof_name } : {}),
		},
	}
}

const attemptLinkLabel = (row) => {
	if (!detail.data.viewer_can_teach) {
		return isDone(row) && row.proof_name ? __('Report') : __('Attempt')
	}
	const label = __('Attempts ({0})').format(String(row.attempts_used))
	return row.best_percentage == null ? label : label + ' · ' + row.best_percentage + '%'
}

const continueWorking = () => {
	const target = detail.data?.continue_target
	if (!target) return
	if (target.type === 'lesson' && target.course && target.number) {
		router.push({
			name: 'Lesson',
			params: {
				courseName: target.course,
				...lessonRouteParams(target.number),
			},
			query: { hw: props.assignmentID },
		})
	} else if (target.type === 'quiz' && target.quiz) {
		router.push({
			name: 'QuizPage',
			params: { quizID: target.quiz },
			query: { hw: props.assignmentID },
		})
	} else if (target.type === 'assignment' && target.assignment) {
		router.push({
			name: 'AssignmentSubmission',
			params: { assignmentID: target.assignment, submissionName: 'new' },
			query: { hw: props.assignmentID },
		})
	} else if (target.type === 'folder' && target.folder) {
		router.push({
			name: 'CourseFolder',
			params: { courseName: target.course, folderName: target.folder },
			query: { hw: props.assignmentID },
		})
	}
}

const acting = ref(false)
const commentDialog = ref('')
const actionComment = ref('')
const actionDays = ref(7)
const revokeOpen = ref(false)
const revokeReason = ref('')

const teacherMenu = computed(() => [
	...(['Review', 'To Do', 'In Progress'].includes(detail.data?.status)
		? [{ label: __('Accept anyway'), icon: 'lucide-check-check', onClick: () => { confirmAcceptance.value = true } }]
		: []),
	{
		// E02: the frozen snapshot PDF -- student, term, materials with links.
		label: 'Скачать задание (PDF)',
		icon: 'lucide-file-down',
		onClick: downloadAssignmentPdf,
	},
	...(looseFiles.value.length || Object.values(attemptReviews.value).some(a => a.sheets.length)
		? [{
			label: 'Скачать все решения (ZIP)',
			icon: 'lucide-file-archive',
			onClick: () => downloadViaAnchor('/api/method/lms.lms.homework_attachments.download_assignment_archive?assignment=' + encodeURIComponent(reviewAssignment.value)),
		}]
		: []),
	{
		label: __('Change deadline'),
		icon: 'lucide-calendar-clock',
		onClick: () => {
			actionDays.value = detail.data?.days || 7
			commentDialog.value = 'deadline'
		},
	},
	{
		label: __('Recall'),
		icon: 'lucide-undo-2',
		onClick: () => {
			revokeReason.value = ''
			revokeOpen.value = true
		},
	},
])

function downloadAssignmentPdf() {
	// F04: a real download through a programmatic anchor -- the server sets
	// Content-Disposition, no popup involved.
	downloadViaAnchor(
		`/api/method/lms.lms.homework_pdf.download_homework_assignment_pdf?name=${encodeURIComponent(
			props.assignmentID
		)}`
	)
}

// E01: the full origin + SPA path of THIS card, so the link works from mail,
// chat and external readers alike.
const studentLink = computed(() => {
	if (!detail.data?.name) return ''
	const basePath = window.lms_path ? `/${window.lms_path}` : '/lms'
	return `${window.location.origin}${basePath}/homework/assignment/${detail.data.name}`
})

const copied = ref(false)

async function copyStudentLink() {
	try {
		await copyText(studentLink.value)
		copied.value = true
		setTimeout(() => (copied.value = false), 2000)
	} catch {
		toast.error(__('Could not copy the link'))
	}
}

const callAction = (url, params) =>
	new Promise((resolve, reject) => {
		createResource({
			url,
			params,
			auto: true,
			onSuccess: resolve,
			onError: reject,
		})
	})

const runAction = async (promise, successMessage) => {
	acting.value = true
	try {
		await promise
		toast.success(__(successMessage))
		detail.reload()
	} catch (err) {
		toast.error(resourceErrorMessage(err, __('Error')))
		console.error(err)
	}
	acting.value = false
}

const confirmAcceptance = ref(false)
watch(() => props.assignmentID, () => { confirmAcceptance.value = false })

const accept = (anyway = false) => {
	if (acting.value) return
	confirmAcceptance.value = false
	return runAction(
		callAction('lms.lms.homework_api.accept_homework', {
			accept_anyway: anyway ? 1 : 0,
			assignment: props.assignmentID,
		}),
		'Accepted'
	)
}

const submitSolution = () =>
	runAction(
		callAction('lms.lms.homework_api.submit_homework_solution', {
			assignment: props.assignmentID,
		}),
		'Sent for review'
	)

const resubmit = () =>
	runAction(
		callAction('lms.lms.homework_api.resubmit_homework', {
			assignment: props.assignmentID,
		}),
		'Sent for review'
	)

const runCommentAction = () => {
	const comment = actionComment.value.trim()
	if (commentDialog.value === 'deadline') {
		const days = Number(actionDays.value)
		if (!Number.isInteger(days) || days < 1) {
			toast.error(__('Number of days must be a whole number of at least 1'))
			return
		}
		commentDialog.value = ''
		return runAction(
			callAction('lms.lms.homework_api.change_homework_deadline', {
				assignment: props.assignmentID,
				days,
			}),
			'Deadline changed'
		)
	}
	if (!comment) {
		toast.error(__('A comment is required'))
		return
	}
	const kind = commentDialog.value
	commentDialog.value = ''
	const url =
		kind === 'return'
			? 'lms.lms.homework_api.return_homework'
			: 'lms.lms.homework_api.reopen_homework'
	return runAction(
		callAction(url, { assignment: props.assignmentID, comment }),
		'Saved'
	)
}

const revoke = async () => {
	const reason = revokeReason.value.trim()
	if (!reason) {
		toast.error(__('A reason is required'))
		return
	}
	revokeOpen.value = false
	await runAction(
		callAction('lms.lms.homework_api.revoke_homework', {
			assignment: props.assignmentID,
			reason,
		}),
		'Recalled'
	)
	router.push({ name: 'HomeworkExecution' })
}
usePageMeta(() => ({ title: __('Homework workspace') }))
</script>

<style>
.hw-progress {appearance:none;border:0;border-radius:4px;overflow:hidden;background:var(--surface-gray-3)}
.hw-progress::-webkit-progress-bar {background:var(--surface-gray-3)}
.hw-progress::-webkit-progress-value {background:var(--surface-teal-7)}
.hw-progress::-moz-progress-bar {background:var(--surface-teal-7)}
[data-testid="homework-detail"] .file-download {
	display:inline-flex; align-items:center; justify-content:center; gap:6px; flex-shrink:0;
	background:var(--surface-teal-2);color:var(--ink-teal-7)!important;border-radius:8px;
	font-size:14px;font-weight:600;min-height:38px;padding:8px 12px;text-decoration:none!important;
}
[data-testid="homework-detail"] .file-download:hover {background:var(--surface-teal-3)}
</style>
