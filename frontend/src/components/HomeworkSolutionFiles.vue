<template>
	<!-- Task #35 (E03): the student's image/document solution files for THIS
	     assignment, up to 100 MB TOGETHER (card #45). The server re-checks ownership,
	     privateness, supported type and quota on every registration. Card #45
	     adds the batch upload (multi-photo, one request per file), the
	     teacher/staff photo gallery and the one-zip archive download. -->
	<section
		v-if="detail.data?.name"
		class="rounded-4 border border-outline-gray-2"
		data-testid="homework-solution-files"
	>
		<div class="flex flex-wrap items-center justify-between gap-2 border-b border-outline-gray-2 px-4 py-2">
			<span class="text-ink-gray-8">{{ __('Solution files') }} · К домашнему заданию</span>
			<span class="flex flex-wrap items-center gap-3">
				<span v-if="!state.loading" class="text-xs text-ink-gray-5" data-testid="solution-quota">
					{{ __('{0} of {1} MB used').format(mbUsed, mbQuota) }}
				</span>
				<!-- Card #45: the whole solution as ONE streamed zip, for the same
				     readers the panel serves (assignment student + teacher +
				     privileged staff -- re-gated server-side on every download). -->
				<a
					v-if="rows.length"
					:href="safeUrl(archiveUrl)"
					class="file-download"
					data-testid="solution-archive-download"
					:download="archiveName"
				>
					<span class="lucide-file-archive size-3.5" aria-hidden="true" />
					{{ __('Download all (ZIP)') }}
				</a>
			</span>
		</div>

		<div v-if="state.loading" class="px-4 py-3 text-sm text-ink-gray-5">
			{{ __('Loading…') }}
		</div>
		<template v-else>
			<HomeworkPhotos v-if="detail.data?.viewer_can_teach" :rows="rows" scope="solution" />

			<div v-if="rows.length" class="divide-y divide-outline-gray-1">
				<div
					v-for="row in rows"
					:key="row.name"
					class="flex items-center gap-2 px-4 py-2"
					:data-testid="`solution-file-${row.name}`"
				>
					<span class="lucide-file size-4 shrink-0 text-ink-gray-5" aria-hidden="true" />
					<span class="min-w-0 flex-1">
						<span class="block truncate text-sm text-ink-gray-8" :title="row.file_name">
							{{ row.file_name }}
						</span>
						<span class="block text-xs text-ink-gray-5">
							{{ formatSize(row.file_size) }} · {{ row.uploaded_by_name }} ·
							{{ formatDate(row.uploaded_at) }}
						</span>
					</span>
					<!-- R05: the download action both readers get -- the student and
					     the assignment's teacher. The URL is the file's own PRIVATE
					     path; serving re-checks the pair's permission on the row, so
					     the anchor is safe to render for any viewer of this panel. -->
					<a
						v-if="row.download_url || row.file_url"
						:href="safeUrl(row.download_url || row.file_url)"
						:download="row.file_name || undefined"
						class="file-download"
						:data-testid="`solution-download-${row.name}`"
					>
						{{ __('Download') }}
					</a>
					<Button
						v-if="row.can_delete"
						variant="ghost"
						size="sm"
						:aria-label="__('Remove file')"
						:data-testid="`solution-remove-${row.name}`"
						@click="removeFile(row)"
					>
						<template #icon>
							<span class="lucide-trash-2 size-4" aria-hidden="true" />
						</template>
					</Button>
				</div>
			</div>
			<p v-else class="px-4 py-3 text-sm text-ink-gray-5">
				{{ __('No files attached yet.') }}
			</p>
			<p
				v-if="rows.length && !state.can_upload"
				class="border-t border-outline-gray-2 px-4 py-2 text-xs text-ink-gray-5"
			>
				{{
					detail.data?.viewer_can_teach
						? __('Download the student solution files to review their work.')
						: __('These files are read-only while the homework is on review or accepted.')
				}}
			</p>

			<p class="px-4 pb-2 text-xs text-ink-gray-5" v-if="state.can_upload">
				{{ __('Images, documents, PDF and text files — up to {0} MB total.').format(mbQuota) }}
			</p>

			<div v-if="state.can_upload" class="border-t border-outline-gray-2 px-4 py-3">
				<!-- Single-request transport (prod incident 2026-10-25), batched for
				     card #45: the picked photos post SEQUENTIALLY, one request per
				     file, straight to the homework endpoint, which stores each file
				     PRIVATE and registers it under the quota verdict in one
				     transaction -- per-file atomicity is preserved, and a mid-batch
				     quota overflow leaves the files that already fit attached. -->
				<SolutionBatchUploader ref="uploader"
					upload-endpoint="/api/method/lms.lms.homework_attachments.upload_solution_file"
					:doctype="'LMS Homework Assignment'"
					:docname="detail.data?.name"
					:is-private="true"
					:validateFile="validateUpload"
					@uploading="setBusy"
					@file-success="registerFile"
					@file-failure="onUploadFailure"
					@batch-done="onBatchDone"
				>
					<template #default="{ uploading, progress, openFileSelector }">
						<div class="flex flex-wrap items-center gap-3">
							<Button
								variant="outline"
								class="w-full"
								size="lg"
								:disabled="uploading || busy"
								data-testid="solution-upload-button"
								@click="openFileSelector"
							>
								<template #prefix>
									<span class="lucide-upload size-4" aria-hidden="true" />
								</template>
								{{ uploading ? __('Uploading…') : __('Attach files') }}
							</Button>
							<span
								v-if="uploading"
								class="text-xs text-ink-gray-5"
								data-testid="solution-upload-progress"
							>
								{{ `${Math.round(progress)}%` }}
							</span>
						</div>
					</template>
				</SolutionBatchUploader>
				</div>
			</template>
		</section>

		<!-- #1904-B: the written-solution quizzes of this homework each carry
		     their own file bundle on the test submission. Every quiz gets its
		     OWN block, explicitly named after the test, so the test's files are
		     never mistaken for the homework's common solution files above.
		     Read-only here in both views: the bundle is managed (uploaded,
		     removed) on the test itself, one set of files for the whole test. -->
		<section
			v-for="bundle in quizBundles"
			:key="bundle.submission"
			class="mt-3 rounded-4 border border-outline-gray-2 bg-surface-gray-1"
			:data-testid="`quiz-bundle-${bundle.quiz}`"
		>
			<div
					class="flex items-center justify-between gap-2 border-b border-outline-gray-2 px-4 py-2"
			>
				<span class="text-ink-gray-8">
					{{ __('Quiz files') }} · {{ bundle.quiz_title }} · Попытка {{ bundle.attempt_number }}
					<b v-if="bundle.ai_manual" class="block text-ink-orange-6">Работа сдана. Учитель должен завершить проверку.</b>
					<span v-else-if="bundle.ai_pending" class="block">Проверяет ИИ</span>
				</span>
				<span class="lucide-paperclip size-4 shrink-0 text-ink-gray-5" aria-hidden="true" />
			</div>
			<HomeworkPhotos :scope="'quiz-' + bundle.submission" :rows="bundle.rows.map(row => ({...row, file_url: bundleUrl(row.name)}))" />
			<div class="divide-y divide-outline-gray-1">
				<div
					v-for="row in bundle.rows"
					:key="row.name"
					class="flex items-center gap-2 px-4 py-2"
					:data-testid="`quiz-bundle-file-${row.name}`"
				>
					<span class="lucide-file size-4 shrink-0 text-ink-gray-5" aria-hidden="true" />
					<span class="min-w-0 flex-1">
						<span class="block truncate text-sm text-ink-gray-8" :title="row.file_name">
							{{ row.file_name }}
						</span>
						<span class="block text-xs text-ink-gray-5">
							{{ formatSize(row.file_size) }}
						</span>
					</span>
					<a
						:href="
							safeUrl(
								`/api/method/lms.lms.homework_attachments.download_quiz_bundle_file?assignment=${encodeURIComponent(
										detail.data?.name || ''
									)}&attachment=${encodeURIComponent(row.name)}`
								)
							"
						:download="row.file_name || undefined"
						class="shrink-0 text-xs text-ink-gray-5 underline"
						:data-testid="`quiz-bundle-download-${row.name}`"
					>
						{{ __('Download') }}
					</a>
				</div>
			</div>
			<p class="border-t border-outline-gray-2 px-4 py-2 text-xs text-ink-gray-5">
				{{
						__(
							'These files were attached to the test «{0}» — one set for the whole test, not the homework’s common files.'
						).format(bundle.quiz_title)
				}}
			</p>
		</section>

		<!-- #1904-B: the teacher's one-click export of everything at once —
		     the homework's common solution files plus every quiz bundle. -->
		<div
			v-if="detail.data?.viewer_can_teach && quizBundles.length"
			class="mt-3"
		>
			<Button
				variant="outline"
				size="sm"
				data-testid="assignment-archive-button"
				@click="downloadArchive"
			>
				<template #prefix>
					<span class="lucide-file-archive size-4" aria-hidden="true" />
				</template>
				{{ __('Download all files (ZIP)') }}
			</Button>
		</div>
	</template>

<script setup>
import { Button, toast, call } from 'frappe-ui'
import { computed, ref, watch } from 'vue'
import { resourceErrorMessage } from '@/utils/resource'
import { safeUrl } from '@/utils/safeUrl'
import { downloadViaAnchor } from '@/utils/download'
import HomeworkPhotos from '@/components/HomeworkPhotos.vue'
import SolutionBatchUploader from '@/components/SolutionBatchUploader.vue'

const props = defineProps({
	// The loaded detail DTO: the server's own viewer flags decide what the
	// student may do here, never the client.
	detail: { type: Object, required: true },
})
const emit = defineEmits(['state', 'uploading'])
const busy = ref(false)
const setBusy = (value) => {
	busy.value = value
	emit('uploading', value)
}

const state = ref({ loading: true, rows: [], can_upload: false, used: 0, quota: 0, remaining: 0, quiz_files: [] })
const rows = computed(() => state.value.rows || [])
// #1904-B: each written-solution quiz's bundle, as its own section.
const bundleUrl = name => '/api/method/lms.lms.homework_attachments.download_quiz_bundle_file?assignment='
	+ encodeURIComponent(props.detail.data?.name || '') + '&attachment=' + encodeURIComponent(name)
const quizBundles = computed(() => state.value.quiz_files || [])
const mbUsed = computed(() =>
	((state.value.used || 0) / (1024 * 1024)).toFixed(1)
)
const mbQuota = computed(() =>
	String(Math.round((state.value.quota || 0) / (1024 * 1024)))
)

// Card #45: one streamed zip of every solution attachment. The endpoint
// re-checks the permission pair (assignment student + teacher + privileged
// staff) and re-reads the rows on every download.
const archiveUrl = computed(() =>
	`/api/method/lms.lms.homework_attachments.download_solution_archive?assignment=${encodeURIComponent(
		props.detail.data?.name || ''
	)}`
)
const archiveName = computed(() =>
	`solution-${props.detail.data?.name || ''}.zip`
)

// E03.3 / R04: warn BEFORE the bytes travel -- the sum of what is stored
// plus the picked file must fit the remaining quota. Called per file in
// pick order, against the cumulative remaining that every successful
// upload refreshes; falsy = allowed, truthy message/Error = blocked before
// the network. The server still re-checks the total on registration.
const validateUpload = (file) => {
	if (file.size > (state.value.remaining ?? 0)) {
		return __('This file does not fit the remaining {0} MB.').format(
			(((state.value.remaining || 0) / (1024 * 1024)) || 0).toFixed(1)
		)
	}
	return null
}

// R04: a transport failure (network, refused upload) is surfaced per file,
// not swallowed -- the failed file is NOT registered, the ones before it
// stay, and the queue stops (SolutionBatchUploader).
const onUploadFailure = (error) => {
	toast.error(
		String(error?.message || error || __('The upload failed. Please retry.'))
	)
}

const reload = () =>
	call('lms.lms.homework_attachments.list_attachments', {
		assignment: props.detail.data?.name,
	})
		.then((data) => {
			state.value = { loading: false, remaining: 0, ...data }
			emit('state', data)
		})
		.catch((err) => {
			state.value = { loading: false, rows: [], can_upload: false, used: 0, quota: 0, remaining: 0 }
			toast.error(resourceErrorMessage(err, __('Error')))
		})

watch(
	() => props.detail.data?.name,
	(name) => {
		if (name) reload()
	},
	{ immediate: true }
)

const uploader = ref(null)
defineExpose({ reload, chooseFiles: () => {
	if (state.value.can_upload && !busy.value) uploader.value?.openFileSelector()
} })

// The upload endpoint did the registering in the same request: its payload
// carries the fresh quota state, which the NEXT queued file's client gate
// (and the server, always) re-checks cumulatively. Whatever shape comes
// back, the panel never depends on parsing it -- the server stays the
// single source of truth, and the batch's end-of-run reload reconciles the
// rows (prod incident 2026-10-25: the old two-step hand-off broke exactly
// there).
const registerFile = (file) => {
	toast.success(__('Attached {0}').format(file?.file_name || __('File')))
	if (file && file.state) {
		state.value = { ...state.value, ...file.state }
	}
}

// End of a batch (finished or stopped): reconcile the rows from the server
// so the panel shows every file that stayed registered -- including after a
// mid-batch quota overflow, where the files that fit must visibly remain.
// (The batch's own uploading=false event has already released the busy
// state; this handler only reconciles.)
const onBatchDone = () => {
	reload()
}

const removeFile = (row) => {
	call('lms.lms.homework_attachments.delete_attachment', {
		attachment: row.name,
	})
		.then(() => {
			toast.success(__('File removed'))
			reload()
		})
		.catch((err) => toast.error(resourceErrorMessage(err, __('Error'))))
}

// #1904-B: the teacher's combined export — common solution files plus
// every quiz bundle — through the server endpoint that enforces the
// teacher-only authority.
const downloadArchive = () => {
	downloadViaAnchor(
		`/api/method/lms.lms.homework_attachments.download_assignment_archive?assignment=${encodeURIComponent(
			props.detail.data?.name || ''
		)}`
	)
}

const formatSize = (bytes) => {
	if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
	if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`
	return `${bytes} B`
}

const formatDate = (value) => {
	if (!value) return ''
	const match = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/.exec(String(value))
	return match ? `${match[3]}.${match[2]}.${match[1]} ${match[4]}:${match[5]}` : ''
}
</script>
