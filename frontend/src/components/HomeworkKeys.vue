<template>
	<details class="text-sm text-ink-gray-8">
		<summary class="cursor-pointer font-medium">
			Ответы и критерии<span v-if="files.length"> ({{ files.length }})</span>
			<span
				class="ml-2 inline-flex items-center gap-1 align-middle text-xs font-normal text-ink-gray-6"
			>
				<span class="lucide-lock-keyhole size-3.5" aria-hidden="true" />
				Только для учителя
			</span>
		</summary>
		<div class="mt-3 space-y-3">
			<p class="leading-5 text-ink-gray-7">
				ИИ сверит письменные решения вне тестов с ответами и критериями по
				пунктам.
				{{
					doctype === 'LMS Homework'
						? 'Файлы будут действовать для новых выдач.'
						: 'Изменения касаются только этой работы.'
				}}
			</p>
			<slot v-if="!docname" />
			<p v-else-if="failed" role="alert">
				Не удалось загрузить список файлов.
				<button type="button" class="underline" @click="load">Повторить</button>
			</p>
			<p v-else-if="loading" role="status">Загружаем ответы…</p>
			<template v-else>
				<ul v-if="files.length" class="divide-y divide-outline-gray-1">
					<li
						v-for="file in files"
						:key="file.name"
						class="flex items-center gap-2"
					>
						<a
							class="inline-flex min-w-0 items-center gap-2 py-2 hover:underline"
							:href="safeUrl(download(file))"
							:download="file.file_name"
							:title="'Скачать ' + file.file_name"
						>
							<span
								class="lucide-download size-4 shrink-0"
								aria-hidden="true"
							/>
							<span class="truncate">{{ file.file_name }}</span>
						</a>
						<button
							type="button"
							class="ml-auto rounded-4 p-2 text-ink-gray-6 hover:text-ink-red-4"
							:aria-label="'Удалить ' + file.file_name"
							:disabled="busy"
							@click="remove(file)"
						>
							<span class="lucide-trash-2 block size-4" aria-hidden="true" />
						</button>
					</li>
				</ul>
				<SolutionBatchUploader
					:is-private="true"
					:doctype="doctype"
					:docname="docname"
					:upload-endpoint="'/api/method/' + api + 'upload'"
					accept=".pdf,.jpg,.jpeg,.png,.webp,.txt"
					hide-success
					@uploading="setBusy"
					@file-success="files.push($event)"
					@batch-done="$event.uploaded && emit('changed')"
					v-slot="{ openFileSelector, uploading, progress }"
				>
					<div class="flex flex-wrap items-center gap-2">
						<Button variant="subtle" :disabled="busy" @click="openFileSelector">
							<template #prefix
								><span class="lucide-paperclip size-4" aria-hidden="true"
							/></template>
							{{
								uploading ? 'Загрузка ' + progress + '%' : 'Прикрепить ответы'
							}}
						</Button>
						<span class="text-xs text-ink-gray-6"
							>PDF до 20 страниц, JPG, PNG, WebP или TXT · до 10 МБ всего</span
						>
					</div>
				</SolutionBatchUploader>
			</template>
		</div>
	</details>
</template>

<script setup>
import { ref, watch } from 'vue'
import { Button, call, toast } from 'frappe-ui'
import SolutionBatchUploader from '@/components/SolutionBatchUploader.vue'
import { safeUrl } from '@/utils/safeUrl'
import { resourceErrorMessage } from '@/utils/resource'

const props = defineProps({
	doctype: { type: String, required: true },
	docname: String,
})
const emit = defineEmits(['changed', 'busy'])
const api = 'lms.lms.homework_keys.'
const files = ref([])
const loading = ref(false)
const failed = ref(false)
const busy = ref(false)
const scope = () => ({ doctype: props.doctype, docname: props.docname })
const download = (file) =>
	'/api/method/' +
	api +
	'download?' +
	new URLSearchParams({ ...scope(), key: file.name })

function setBusy(value) {
	busy.value = value
	emit('busy', value)
}

async function load() {
	files.value = []
	if (!props.docname) return
	loading.value = true
	failed.value = false
	try {
		files.value = await call(api + 'list_keys', scope())
	} catch {
		failed.value = true
	} finally {
		loading.value = false
	}
}
watch(() => props.docname, load, { immediate: true })

async function remove(file) {
	if (!window.confirm('Удалить «' + file.file_name + '» из ответов?')) return
	setBusy(true)
	try {
		await call(api + 'remove', { ...scope(), key: file.name })
		files.value = files.value.filter((f) => f.name !== file.name)
		emit('changed')
	} catch (error) {
		toast.error(resourceErrorMessage(error, 'Не удалось удалить файл'))
	} finally {
		setBusy(false)
	}
}
</script>
