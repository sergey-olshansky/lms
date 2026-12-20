<template>
	<!-- Card #47: the solution files of one quiz submission. Draft mode is the
	     learner's staging pane while the attempt is being sat (upload + remove,
	     quota line, one bundle for the WHOLE submission); readonly mode is the
	     finished bundle on the result screen, in the learner's report and on
	     the teacher's grading page. The server re-checks ownership, supported
	     type, privateness and the 100 MiB total on every upload. -->
	<section
		class="rounded-4 border border-outline-gray-2"
		data-testid="quiz-solution-files"
		:aria-label="__('Solution files')"
	>
		<div
			class="flex flex-wrap items-center justify-between gap-2 border-b border-outline-gray-2 px-4 py-2"
		>
			<span class="text-ink-gray-8">{{ __('Solution files') }}</span>
			<SolutionQuota v-if="editable && !loading" data-testid="quiz-files-quota"
				:used="state.used" :quota="state.quota" :remaining="remaining" :busy="busy || locked" @refresh="refresh()" />
		</div>

		<div v-if="loading" class="px-4 py-3 text-sm text-ink-gray-5">
			{{ __('Loading…') }}
		</div>
		<template v-else>
			<HomeworkPhotos v-if="gallery.length" :rows="gallery" scope="quiz" :reviews="reviews" :include-documents="reviewed" />
			<ul v-if="rows.length && !reviewed" class="divide-y divide-outline-gray-1" aria-live="polite">
				<li
					v-for="row in rows"
					:key="row.name"
					class="flex items-center gap-2 px-4 py-2"
					:data-testid="`quiz-file-${row.name}`"
				>
					<span
						class="lucide-file size-4 shrink-0 text-ink-gray-5"
						aria-hidden="true"
					/>
					<span class="min-w-0 flex-1">
						<span
							class="block truncate text-sm text-ink-gray-8"
							:title="row.file_name"
						>
							{{ row.file_name }}
						</span>
						<span class="block text-xs text-ink-gray-5">
							{{ quotaSize(row.file_size) }}
						</span>
					</span>
					<!-- The file's own PRIVATE url: serving re-checks the pair's
					     permission on the attachment row, so the anchor is safe
					     to render for any viewer of this panel (member or
					     reviewer). -->
					<a
						v-if="safeUrl(row.file_url)"
						:href="safeUrl(row.file_url) + '?download=1'"
						:download="row.file_name || undefined"
						class="shrink-0 text-xs text-ink-gray-5 underline"
						:aria-label="__('Download file {0}').format(row.file_name)"
					>
						{{ __('Download') }}
					</a>
					<Button
						v-if="editable"
						variant="ghost"
						size="sm"
						:disabled="busy || locked"
						:aria-label="__('Remove file {0}').format(row.file_name)"
						:data-testid="`quiz-file-remove-${row.name}`"
						@click="removeFile(row)"
					>
						<template #icon>
							<span class="lucide-trash-2 size-4" aria-hidden="true" />
						</template>
					</Button>
				</li>
			</ul>
			<p v-else-if="unavailable && !editable" class="px-4 py-3 text-sm text-ink-gray-6">
				Не удалось получить список файлов.
				<button type="button" class="underline" :disabled="busy" @click="refresh()">Повторить</button>
			</p>
			<p v-else-if="!gallery.length && !unavailable" class="px-4 py-3 text-sm text-ink-gray-5">
				{{
					editable
						? __(
								'No files attached yet. You can attach photos or documents with your solutions.'
						  )
						: __('No files were attached to this submission.')
				}}
			</p>

			<p
				v-if="editable && state.quota"
				class="px-4 pb-2 text-xs text-ink-gray-5"
			>
				{{
					__(
						'One set of files for the whole submission — not per question. Images, documents, PDF and text files, up to {0} MB total.'
					).format(mbQuota)
				}}
			</p>

			<template v-if="editable">
				<p class="px-4 pb-2 text-sm text-ink-gray-6">
					Добавляйте фото по одному или сразу несколько до завершения теста. Подпишите номер каждого задания. Если вы также ввели ответ в тесте, при проверке по ключу учитывается введённый ответ.
				</p>
				<div class="border-t border-outline-gray-2 px-4 py-3">
					<!-- Single-request transport (the homework incident
					     2026-10-25): the bytes are posted straight to the quiz
					     endpoint, which stores the file PRIVATE and registers it
					     under the quota verdict in one transaction. -->
					<SolutionBatchUploader
						:key="quiz"
						:disabled="busy || locked"
						hide-success
						upload-endpoint="/api/method/lms.lms.quiz_submission_attachments.upload_quiz_attachment"
						:doctype="'LMS Quiz'"
						:docname="quiz"
						:is-private="true"
						:validateFile="validateUpload"
						@uploading="uploading"
						@file-success="registerFile"
					>
						<template #default="{ uploading, progress, openFileSelector }">
							<div class="flex items-center gap-3">
								<Button
									variant="outline"
									size="sm"
									:disabled="uploading || busy || locked"
									data-testid="quiz-files-upload-button"
									@click="openFileSelector"
								>
									<template #prefix>
										<span
											class="lucide-upload size-4"
											aria-hidden="true"
										/>
									</template>
									{{ uploading ? __('Uploading…') : __('Attach files') }}
								</Button>
								<span
									v-if="uploading"
									class="text-xs text-ink-gray-5"
									data-testid="quiz-files-upload-progress"
									role="status"
								>
									{{ `${Math.round(progress)}%` }}
								</span>
							</div>
						</template>
					</SolutionBatchUploader>
				</div>
			</template>

			<div
				v-if="canArchive && rows.length"
				class="border-t border-outline-gray-2 px-4 py-3"
			>
				<Button
					variant="outline"
					size="sm"
					data-testid="quiz-files-zip"
					@click="downloadArchive"
				>
					<template #prefix>
						<span class="lucide-file-archive size-4" aria-hidden="true" />
					</template>
					{{ __('Download all (ZIP)') }}
				</Button>
			</div>
		</template>
	</section>
</template>

<script setup lang="ts">
import { Button, call, toast } from 'frappe-ui'
import SolutionBatchUploader from '@/components/SolutionBatchUploader.vue'
import { solutionFiles } from '@/utils/solutionReview'
import HomeworkPhotos from '@/components/HomeworkPhotos.vue'
import { computed } from 'vue'
import SolutionQuota from '@/components/SolutionQuota.vue'
import { quotaSize, useSolutionAttachments, type SolutionBundle } from '@/composables/useSolutionAttachments'
import { openExternal } from '@/utils/openExternal'
import { safeUrl } from '@/utils/safeUrl'
import type { QuizAttachmentRow } from '@/types'

const props = withDefaults(
	defineProps<{
		/** Draft mode: the quiz being sat; the member stages their bundle. */
		quiz?: string
		/** Readonly mode: the finished submission whose bundle is shown. */
		submission?: string
		/** Draft (upload + remove) vs readonly (the bound bundle). */
		editable?: boolean
		locked?: boolean
		/** The teacher's grading pane adds the one-click ZIP (reviewer-only
		 * endpoint; the member keeps per-file links). */
		canArchive?: boolean
		reviews?: Record<string, unknown[]>
		evidenceFiles?: QuizAttachmentRow[]
	}>(),
	{
		quiz: '',
		submission: '',
		editable: false,
		locked: false,
		canArchive: false,
	}
)

const emit = defineEmits<{ busy: [value: boolean]; state: [data: { rows?: QuizAttachmentRow[]; count?: number }] }>()

const { state, busy, loading, unavailable, remaining, mbQuota, reload, refresh, uploading, validateUpload, registerFile } =
	useSolutionAttachments<QuizAttachmentRow>(
		() => props.editable ? (props.quiz && 'draft:' + props.quiz) : (props.submission && 'submission:' + props.submission),
		() => props.editable
			? call<SolutionBundle<QuizAttachmentRow>>('lms.lms.quiz_submission_attachments.get_draft_attachments', { quiz: props.quiz })
			: call<SolutionBundle<QuizAttachmentRow>>('lms.lms.quiz_submission_attachments.get_submission_attachments', { submission: props.submission }),
		data => emit('state', data),
		value => emit('busy', value),
	)

const rows = computed(() => state.value.rows)
const gallery = computed(() => solutionFiles([{ files: rows.value }], props.evidenceFiles))
const reviewed = computed(() => !props.editable && !!Object.keys(props.reviews || {}).length)

const removeFile = (row: QuizAttachmentRow) => refresh(async () => {
	await call('lms.lms.quiz_submission_attachments.delete_quiz_attachment', { attachment: row.name })
	toast.success(__('File removed'))
})

const downloadArchive = () => {
	if (!props.submission) return
	openExternal(
		`/api/method/lms.lms.quiz_submission_attachments.download_submission_archive?submission=${encodeURIComponent(
			props.submission
		)}`
	)
}

defineExpose({ reload })

</script>
