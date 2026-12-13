<template>
	<div class="space-y-2 text-sm">
		<input
			ref="picker"
			type="file"
			class="hidden"
			accept=".jpg,.jpeg,.png"
			multiple
			@change="select"
		/>
		<Button :disabled="busy" @click="picker?.click()"
			><template #prefix><Images class="size-4" /></template
			>{{ __('Add images') }}</Button
		>
		<div
			v-if="items.length"
			class="space-y-3 rounded-6 border border-outline-gray-2 p-3"
		>
			<p>
				{{
					__(
						'Images will be added to the end of the lesson. Adjacent images appear as a gallery.'
					)
				}}
			</p>
			<div
				v-for="(item, i) in items"
				:key="item.id"
				class="flex items-center gap-2"
			>
				<img
					v-preview="item.file"
					alt=""
					class="h-12 w-12 rounded-4 object-contain"
				/>
				<span class="min-w-0 flex-1 break-words">{{ item.file.name }}</span>
				<Button
					:disabled="busy || i === 0"
					:aria-label="__('Move up')"
					@click="move(i, -1)"
					><template #icon><ArrowUp class="size-4" /></template
				></Button>
				<Button
					:disabled="busy || i === items.length - 1"
					:aria-label="__('Move down')"
					@click="move(i, 1)"
					><template #icon><ArrowDown class="size-4" /></template
				></Button>
				<Button :disabled="busy" :aria-label="__('Remove')" @click="remove(i)"
					><template #icon><X class="size-4" /></template
				></Button>
			</div>
			<Button variant="solid" :loading="busy" @click="send"
				>{{ __('Insert images') }} ({{ items.length }})</Button
			>
		</div>
	</div>
</template>
<script setup lang="ts">
import { ref, onBeforeUnmount } from 'vue'
import { Button, toast, useFileUpload } from 'frappe-ui'
import { ArrowUp, ArrowDown, Images, X } from 'lucide-vue-next'
import { transliterateFileName } from '@/utils/transliterateFileName'
const props = defineProps<{ docname: string }>()
type ImageBlock = { file_url: string; file_type: string }
const emit = defineEmits<{ insert: [ImageBlock[]] }>()
const picker = ref<HTMLInputElement>()
const busy = ref(false)
const items = ref<{ file: File; id: number; uploaded?: ImageBlock }[]>([])
const controller = new AbortController()
let nextId = 0
// Only local file objects can be previewed. Revoke each temporary URL with its thumbnail.
const vPreview = {
	mounted(el: HTMLImageElement, { value }: { value: File }) {
		el.src = URL.createObjectURL(value)
	},
	unmounted(el: HTMLImageElement) {
		URL.revokeObjectURL(el.src)
	},
}
function select() {
	const input = picker.value!
	const files = Array.from(input.files || [])
	input.value = ''
	if (files.some((f) => !/[.](png|jpe?g)$/i.test(f.name))) {
		toast.error(__('Choose JPG or PNG images.'))
		return
	}
	for (const file of files) items.value.push({ file, id: ++nextId })
}
function remove(i: number) {
	items.value.splice(i, 1)
}
function move(i: number, d: number) {
	items.value.splice(i + d, 0, items.value.splice(i, 1)[0])
}
async function send() {
	if (busy.value || !props.docname) return
	const docname = props.docname
	busy.value = true
	try {
		const uploader = useFileUpload()
		for (const item of items.value) {
			if (item.uploaded) continue
			const file = item.file
			const renamed = new File([file], transliterateFileName(file.name), {
				type: file.type,
			})
			const result = await uploader.upload(renamed, {
				private: true,
				doctype: 'Course Lesson',
				docname,
				fieldname: 'content',
				signal: controller.signal,
			})
			if (controller.signal.aborted || props.docname !== docname) return
			if (!result.file_url) throw new Error()
			item.uploaded = {
				file_url: result.file_url,
				file_type:
					result.file_type || file.name.split('.').pop()!.toUpperCase(),
			}
		}
		emit(
			'insert',
			items.value.map((item) => item.uploaded!)
		)
		while (items.value.length) remove(0)
	} catch {
		if (!controller.signal.aborted)
			toast.error(
				__('Could not upload images. Retry or remove the failed file.')
			)
	} finally {
		busy.value = false
	}
}
onBeforeUnmount(() => {
	controller.abort()
})
</script>
