<template>
	<!-- Task #35 (E03): the student's image/document solution files for THIS
	     assignment, up to 20 MB TOGETHER. The server re-checks ownership,
	     privateness, supported type and quota on every registration. -->
	<section
		v-if="detail.data?.name"
		class="rounded-4 border border-outline-gray-2"
		data-testid="homework-solution-files"
	>
		<div class="flex items-center justify-between gap-2 border-b border-outline-gray-2 px-4 py-2">
			<span class="text-ink-gray-8">{{ __('Solution files') }}</span>
			<span v-if="!state.loading" class="text-xs text-ink-gray-5" data-testid="solution-quota">
				{{ __('{0} of {1} MB used').format(mbUsed, mbQuota) }}
			</span>
		</div>

		<div v-if="state.loading" class="px-4 py-3 text-sm text-ink-gray-5">
			{{ __('Loading…') }}
		</div>
		<template v-else>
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
						class="shrink-0 text-xs text-ink-gray-5 underline"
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
				<!-- Single-request transport (prod incident 2026-10-25): the
				     bytes are posted straight to the homework endpoint, which
				     stores the file PRIVATE and registers it under the quota
				     verdict in one transaction -- no client-side hand-off of a
				     generic-upload response, and no generic-endpoint mime
				     allowlist for website users, while the homework endpoint accepts
				     the supported image and document formats. -->
				<FileUploader
					upload-endpoint="/api/method/lms.lms.homework_attachments.upload_solution_file"
					:doctype="'LMS Homework Assignment'"
					:docname="detail.data?.name"
					:private="true"
					:validateFile="validateUpload"
					@success="registerFile"
					@failure="onUploadFailure"
				>
					<template #default="{ uploading, progress, openFileSelector }">
						<div class="flex items-center gap-3">
							<Button
								variant="outline"
								size="sm"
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
				</FileUploader>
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
			:key="bundle.quiz"
			class="mt-3 rounded-4 border border-outline-gray-2 bg-surface-gray-1"
			:data-testid="`quiz-bundle-${bundle.quiz}`"
		>
			<div
					class="flex items-center justify-between gap-2 border-b border-outline-gray-2 px-4 py-2"
			>
				<span class="text-ink-gray-8">
					{{ __('Quiz files') }} · {{ bundle.quiz_title }}
				</span>
				<span class="lucide-paperclip size-4 shrink-0 text-ink-gray-5" aria-hidden="true" />
			</div>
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
			v-if="detail.data?.viewer_can_teach && (rows.length || quizBundles.length)"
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
import { Button, FileUploader, toast, call } from 'frappe-ui'
import { computed, ref, watch } from 'vue'
import { resourceErrorMessage } from '@/utils/resource'
import { safeUrl } from '@/utils/safeUrl'
import { downloadViaAnchor } from '@/utils/download'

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

const state = ref({ loading: true, rows: [], can_upload: false, used: 0, quota: 0, quiz_files: [] })
const rows = computed(() => state.value.rows || [])
// #1904-B: each written-solution quiz's bundle, as its own section.
const quizBundles = computed(() => state.value.quiz_files || [])
const mbUsed = computed(() =>
	((state.value.used || 0) / (1024 * 1024)).toFixed(1)
)
const mbQuota = computed(() =>
	String(Math.round((state.value.quota || 0) / (1024 * 1024)))
)

// E03.3 / R04: warn BEFORE the bytes travel -- the sum of what is stored
// plus the picked file must fit the remaining quota. The FileUploader
// contract is falsy = allowed, truthy message/Error = blocked before the
// network; the server still re-checks the total on registration.
const validateUpload = (file) => {
	if (file.size > (state.value.remaining ?? 0)) {
		return __('This file does not fit the remaining {0} MB.').format(
			(((state.value.remaining || 0) / (1024 * 1024)) || 0).toFixed(1)
		)
	}
	setBusy(true)
	return null
}

// R04: a transport failure (network, refused upload) is surfaced, not
// swallowed -- the file is NOT registered, so the panel stays truthful.
const onUploadFailure = (error) => {
	setBusy(false)
	toast.error(
		String(error?.message || error || __('The upload failed. Please retry.'))
	)
}

const reload = () =>
	call('lms.lms.homework_attachments.list_attachments', {
		assignment: props.detail.data?.name,
	})
		.then((data) => {
			state.value = { loading: false, ...data }
			emit('state', data)
		})
		.catch((err) => {
			state.value = { loading: false, rows: [], can_upload: false, used: 0, quota: 0 }
			toast.error(resourceErrorMessage(err, __('Error')))
		})

watch(
	() => props.detail.data?.name,
	(name) => {
		if (name) reload()
	},
	{ immediate: true }
)

defineExpose({ reload })

// The upload endpoint did the registering in the same request: its payload
// carries the fresh quota state. Whatever shape comes back, the panel never
// depends on parsing it -- the server stays the single source of truth, and
// reload() reconciles the rows (prod incident 2026-10-25: the old two-step
// hand-off broke exactly there).
const registerFile = (file) => {
	toast.success(__('File attached'))
	if (file && file.state) {
		state.value = { ...state.value, ...file.state }
	}
	reload()
	setBusy(false)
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
