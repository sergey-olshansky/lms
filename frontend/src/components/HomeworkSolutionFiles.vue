<template>
	<!-- Task #35 (E03): the student's image/document solution files for THIS
	     assignment, up to 100 MB TOGETHER (card #45). The server re-checks ownership,
	     privateness, supported type and quota on every registration. Card #45
	     adds the batch upload (multi-photo, one request per file), the
	     teacher/staff photo gallery and the one-zip archive download. -->
	<section v-if="detail.data?.name && (rows.length || state.can_upload || loading || unavailable)"
		class="hw-files" data-testid="homework-solution-files">
		<div v-if="loading" class="hw-muted">{{ __('Loading…') }}</div>
		<template v-else>
			<div class="hw-split flex-wrap" :class="{ 'hw-surface': primaryUpload }">
				<div v-if="rows.length || detail.data.require_solution">
					<h3>{{ detail.data.viewer_can_teach ? __('Student solution') :
						!rows.length ? __('Submit a solution file') : __('My solution') }}</h3>
					<span v-if="!rows.length && state.quota" class="hw-small">{{ __('Images, documents, PDF and text files — up to {0} MB total.').format(mbQuota) }}</span>
				</div>
				<div class="solution-actions min-w-0">
					<SolutionQuota v-if="state.can_upload || unavailable" data-testid="solution-quota"
						:used="state.used" :quota="state.quota" :remaining="remaining" :busy="busy || locked" @refresh="refresh()" />
					<a v-if="rows.length" :href="safeUrl(archiveUrl)" class="file-download" data-testid="solution-archive-download"
						:title="__('Download all (ZIP)')" :download="archiveName">
						<span class="lucide-file-archive size-4" aria-hidden="true" /> ZIP
					</a>
					<SolutionBatchUploader v-if="state.can_upload" ref="uploader" :key="detail.data.name" :disabled="busy || locked" hide-success
						upload-endpoint="/api/method/lms.lms.homework_attachments.upload_solution_file"
						:doctype="'LMS Homework Assignment'"
						:docname="detail.data?.name"
						:is-private="true"
						:validateFile="validateUpload"
						@uploading="uploading"
						@file-success="registerFile"
					>
						<template #default="{ uploading, progress, openFileSelector }">
							<button type="button" :class="primaryUpload ? 'hw-primary' : 'hw-link'"
								:disabled="uploading || busy || locked" data-testid="solution-upload-button"
								:title="__('Images, documents, PDF and text files — up to {0} MB total.').format(mbQuota)"
								@click="openFileSelector">
								<span class="lucide-paperclip size-4" aria-hidden="true" />
								{{ uploading ? __('Uploading…') : __('Attach files') }}
								<span v-if="uploading" data-testid="solution-upload-progress">{{ Math.round(progress) }}%</span>
							</button>
						</template>
					</SolutionBatchUploader>
				</div>
			</div>
			<HomeworkPhotos v-if="detail.data?.viewer_can_teach" :rows="rows" scope="solution" />
			<div v-for="row in rows" :key="row.name" class="hw-row hw-file" :data-testid="'solution-file-' + row.name">
				<span class="lucide-file size-4 shrink-0 hw-muted" aria-hidden="true" />
				<a v-if="row.download_url || row.file_url" :href="safeUrl(row.download_url || row.file_url)"
					:download="row.file_name || undefined" class="file-name" :title="__('Download') + ' · ' + formatDate(row.uploaded_at)"
					:data-testid="'solution-download-' + row.name">{{ row.file_name }}
					<span class="hw-small ms-2">{{ quotaSize(row.file_size) }}</span>
				</a>
				<span v-else class="file-name">{{ row.file_name }}</span>
				<Button v-if="row.can_delete" :disabled="busy || locked" variant="ghost" size="sm" :aria-label="__('Remove file')"
					:data-testid="'solution-remove-' + row.name" @click="removeFile(row)">
					<template #icon><span class="lucide-trash-2 size-4" aria-hidden="true" /></template>
				</Button>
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
					class="cursor-pointer px-4 py-3 text-sm font-medium"
			>
				<span class="text-ink-gray-8">
					{{ __('Quiz files') }} · {{ bundle.quiz_title }} · Попытка {{ bundle.attempt_number }}
					<b v-if="bundle.ai_manual" class="ml-1 text-ink-orange-7">Тест ожидает проверки</b>
					<span v-else-if="bundle.ai_pending" class="block">Проверяется</span>
				</span>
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
							{{ quotaSize(row.file_size) }}
						</span>
					</span>
					<a
						:href="safeUrl(bundleUrl(row.name))"
						:download="row.file_name || undefined"
						class="shrink-0 text-xs text-ink-gray-5 underline"
						:data-testid="`quiz-bundle-download-${row.name}`"
					>
						{{ __('Download') }}
					</a>
				</div>
			</div>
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
import { computed, ref } from 'vue'
import SolutionQuota from '@/components/SolutionQuota.vue'
import { quotaSize, useSolutionAttachments } from '@/composables/useSolutionAttachments'
import { safeUrl } from '@/utils/safeUrl'
import { downloadViaAnchor } from '@/utils/download'
import HomeworkPhotos from '@/components/HomeworkPhotos.vue'
import SolutionBatchUploader from '@/components/SolutionBatchUploader.vue'

const props = defineProps({
	// The loaded detail DTO: the server's own viewer flags decide what the
	// student may do here, never the client.
	detail: { type: Object, required: true },
	primaryUpload: Boolean,
	locked: Boolean,
})
const emit = defineEmits(['state', 'uploading'])
const { state, busy, loading, unavailable, remaining, mbQuota, reload, refresh, uploading, validateUpload, registerFile } =
	useSolutionAttachments(
		() => props.detail.data?.name,
		() => call('lms.lms.homework_attachments.list_attachments', { assignment: props.detail.data?.name }),
		data => emit('state', data),
		value => emit('uploading', value),
	)
const rows = computed(() => state.value.rows)
// #1904-B: each written-solution quiz's bundle, as its own section.
const bundleUrl = name => '/api/method/lms.lms.homework_attachments.download_quiz_bundle_file?assignment='
	+ encodeURIComponent(props.detail.data?.name || '') + '&attachment=' + encodeURIComponent(name)
const quizBundles = computed(() => state.value.quiz_files || [])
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

const uploader = ref(null)
defineExpose({ reload, chooseFiles: () => {
	if (state.value.can_upload && !busy.value) uploader.value?.openFileSelector()
} })

const removeFile = (row) => refresh(async () => {
	await call('lms.lms.homework_attachments.delete_attachment', { attachment: row.name })
	toast.success(__('File removed'))
})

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

const formatDate = (value) => {
	if (!value) return ''
	const match = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/.exec(String(value))
	return match ? `${match[3]}.${match[2]}.${match[1]} ${match[4]}:${match[5]}` : ''
}
</script>
