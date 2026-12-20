<template>
	<!-- Card #45: the batch solution uploader. The vendored frappe-ui
	     FileUploader posts only files[0]; this local wrap keeps its exact
	     transport (FileUploadHandler XHR to upload_solution_file, private
	     storage, CSRF header) and adds the multi-photo queue: the picked
	     files upload SEQUENTIALLY -- one request per file -- so every
	     per-file verdict (ownership, container, cumulative quota) stays
	     atomic on the server. A failed file reports its cause and stops the
	     queue; the files already uploaded stay. -->
	<div class="min-w-0 max-w-full" data-testid="solution-batch-uploader">
		<input ref="input" type="file" :disabled="disabled || busy" :accept="accept" multiple class="hidden" @change="onFilesPicked" />
		<slot
			v-bind="{
				uploading: busy,
				progress: overallProgress,
				openFileSelector,
				queue,
			}"
		>
			<button type="button" :disabled="busy || disabled" @click="openFileSelector">
				{{ busy ? __('Uploading…') : __('Attach files') }}
			</button>
		</slot>

		<!-- Per-photo feedback: name, size, live progress and the failed
		     file's cause-named verdict, in pick order. -->
		<ul v-if="visibleQueue.length" class="mt-3 space-y-1" data-testid="solution-batch-queue">
			<li
				v-for="item in visibleQueue"
				:key="item.id"
				class="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs"
				:data-testid="`batch-item-${item.id}`"
			>
				<span
					:class="{
						'lucide-check size-4 shrink-0 text-ink-green-3': item.status === 'success',
						'lucide-alert-circle size-4 shrink-0 text-ink-red-6':
							item.status === 'failed' || item.status === 'blocked',
						'lucide-loader-circle size-4 shrink-0 animate-spin text-ink-gray-5':
							item.status === 'uploading',
						'lucide-circle-dot size-4 shrink-0 text-ink-gray-4': item.status === 'pending',
					}"
					aria-hidden="true"
				/>
				<span class="min-w-20 flex-1 truncate text-ink-gray-7" :title="item.file.name">
					{{ item.file.name }}
					<span class="text-ink-gray-5">· {{ quotaSize(item.file.size) }}</span>
				</span>
				<span
					v-if="item.status === 'uploading'"
					class="shrink-0 text-ink-gray-5"
					:data-testid="`batch-progress-${item.id}`"
				>
					{{ `${Math.round(item.progress)}%` }}
				</span>
				<span class="shrink-0 text-ink-gray-6" :data-testid="`batch-status-${item.id}`">
					{{ statusLabel(item.status) }}
				</span>
				<span
					v-if="item.error"
					class="w-full break-words text-ink-red-6"
					:data-testid="`batch-error-${item.id}`"
				>
					{{ item.error }}
				</span>
				<button v-if="item.status === 'failed' || item.status === 'blocked'" type="button"
					class="min-h-8 font-medium text-ink-gray-8 underline" :disabled="busy || disabled"
					:aria-label="'Повторить загрузку ' + item.file.name" :data-testid="'retry-file-' + item.id"
					@click="uploadItems([item])">
					Повторить
				</button>
			</li>
		</ul>
		<button v-if="retryable.length > 1" type="button" class="mt-1 min-h-8 text-sm font-medium underline"
			data-testid="retry-batch" :disabled="busy || disabled" @click="uploadItems(retryable)">
			Загрузить оставшиеся файлы ({{ retryable.length }})
		</button>
	</div>
</template>

<script setup>
import { quotaSize } from '@/composables/useSolutionAttachments'
import { FileUploadHandler } from 'frappe-ui'
import { computed, ref } from 'vue'

const props = defineProps({
	// The homework single-request endpoint: bytes, private storage and the
	// quota registration commit together per file.
	uploadEndpoint: { type: String, required: true },
	doctype: { type: String, default: '' },
	docname: { type: String, default: '' },
	isPrivate: { type: Boolean, default: true },
	accept: String,
	hideSuccess: Boolean,
	disabled: Boolean,
	// Per-file gate called BEFORE each POST (falsy = allowed, truthy
	// message/Error = blocked). The parent feeds it the CURRENT cumulative
	// remaining bytes, so a batch cannot outsmart the quota client-side --
	// and the server still re-checks under its advisory lock.
	validateFile: { type: Function, default: null },
})
const emit = defineEmits(['uploading', 'file-success', 'file-failure', 'batch-done'])

const input = ref(null)
const queue = ref([])
const busy = ref(false)
const retryable = computed(() => queue.value.filter(item => item.status === 'failed' || item.status === 'blocked'))
const visibleQueue = computed(() =>
	props.hideSuccess ? queue.value.filter(item => item.status !== 'success') : queue.value
)

const overallProgress = computed(() => {
	const items = queue.value
	if (!items.length) return 0
	const total = items.reduce((sum, item) => sum + (item.file.size || 1), 0)
	const done = items.reduce(
		(sum, item) =>
			sum +
			(item.status === 'success'
				? item.file.size || 1
				: ((item.file.size || 1) * (item.progress || 0)) / 100),
		0
	)
	return Math.round((done / total) * 100)
})

const uploadOptions = computed(() => ({
	private: props.isPrivate,
	folder: 'Home',
	doctype: props.doctype,
	docname: props.docname,
	upload_endpoint: props.uploadEndpoint,
}))

const openFileSelector = () => {
	if (!busy.value && !props.disabled) input.value?.click()
}

const messageOf = (error) => {
	if (!error) return ''
	if (error.status === 0 || error.kind === 'network') return 'Связь прервалась. Проверьте список файлов и повторите загрузку.'
	if (error.kind === 'abort') return 'Загрузка отменена.'
	if (error.status === 413 || error.kind === 'file-size') return 'Файл превышает ограничение сервера. Уменьшите размер файла.'
	if (error.message === 'Error Uploading File') return __('The upload failed. Please retry.')
	if (error instanceof Error) return error.message
	if (typeof error === 'string') return error
	return error.message || ''
}

// The pick loop: strictly sequential, one POST per file. A refusal (blocked
// by the client gate or rejected by the server) marks the file with its
// cause and STOPS the queue -- anything not yet uploaded stays visibly
// unuploaded instead of failing silently.
const onFilesPicked = (event) => {
	const target = event.target
	const files = Array.from(target.files || [])
	target.value = ''
	if (!files.length || busy.value || props.disabled) return

	queue.value = files.map((file, index) => ({ id: String(index), file }))
	return uploadItems(queue.value)
}

const uploadItems = async (items) => {
	if (busy.value || props.disabled || !items.length) return
	busy.value = true
	const target = uploadOptions.value
	for (const item of items) {
		Object.assign(item, { status: 'pending', progress: 0, error: '' })
	}

	let stopped = false
	let uploaded = 0
	let failed = 0
	let blocked = 0
	emit('uploading', true)
	for (const item of items) {
		if (target !== uploadOptions.value) break
		if (stopped) {
			item.status = 'blocked'
			blocked += 1
			continue
		}
		const verdict = await runValidate(item.file)
		if (target !== uploadOptions.value) break
		if (verdict) {
			item.status = 'failed'
			item.error = messageOf(verdict) || __('The file was not uploaded.')
			failed += 1
			stopped = true
			emit('file-failure', verdict)
			continue
		}
		try {
			const response = await uploadOne(item)
			if (target !== uploadOptions.value) break
			item.status = 'success'
			uploaded += 1
			emit('file-success', response ?? {})
		} catch (error) {
			item.status = 'failed'
			item.error = messageOf(error) || __('The upload failed. Please retry.')
			failed += 1
			stopped = true
			emit('file-failure', error)
		}
	}
	busy.value = false
	emit('uploading', false)
	emit('batch-done', { uploaded, failed, blocked, total: items.length })
}

const runValidate = async (file) => {
	if (typeof props.validateFile !== 'function') return null
	try {
		return await props.validateFile(file)
	} catch (error) {
		return error
	}
}

const uploadOne = (item) =>
	new Promise((resolve, reject) => {
		const uploader = new FileUploadHandler()
		uploader.on('start', () => {
			item.status = 'uploading'
			item.progress = 0
		})
		uploader.on('progress', (data) => {
			item.progress = data && data.total ? (data.uploaded / data.total) * 100 : 0
		})
		uploader.on('finish', () => {
			item.progress = 100
		})
		uploader.upload(item.file, uploadOptions.value).then(resolve, reject)
	})

const statusLabel = (status) =>
	({
		pending: __('Waiting'),
		uploading: __('Uploading'),
		success: __('Attached'),
		failed: __('Upload failed'),
		blocked: __('Not uploaded'),
	}[status] || status)

defineExpose({ openFileSelector, queue })
</script>
