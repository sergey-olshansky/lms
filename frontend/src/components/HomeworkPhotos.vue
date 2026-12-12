<template>
	<div
		v-if="photos.length"
		class="flex flex-wrap gap-2 px-4 py-3"
		:data-testid="scope + '-gallery'"
	>
		<button
			v-for="photo in photos"
			:key="photo.name"
			type="button"
			class="overflow-hidden rounded-4 border border-outline-gray-2 hover:border-outline-gray-4"
			:aria-label="__('Open photo {0}').format(photo.file_name)"
			:data-testid="scope + '-photo-' + photo.name"
			@click="selected = photo.name"
		>
			<img :src="safeUrl(photo.file_url)" :alt="photo.file_name" class="size-20 object-cover" loading="lazy" />
		</button>
		<Dialog v-if="current" :open="true" size="4xl" :title="current.file_name" @update:open="close">
			<template #default>
				<div
					:data-testid="scope + '-photo-lightbox'"
					@keydown.left.prevent="step(-1)"
					@keydown.right.prevent="step(1)"
				>
					<img
						:key="current.name"
						:src="safeUrl(current.file_url)"
						:alt="current.file_name"
						class="mx-auto max-h-[70vh] max-w-full object-contain"
						:data-testid="scope + '-photo-full'"
						@error="failed = true"
					/>
					<p v-if="failed" class="text-center text-sm">{{ __('Preview unavailable. Download the file to view it.') }}</p>
					<div class="mt-3 flex flex-wrap items-center justify-center gap-3 text-sm">
						<button v-if="photos.length > 1" type="button" :aria-label="__('Previous image')" @click="step(-1)">←</button>
						<span>{{ index + 1 }} / {{ photos.length }}</span>
						<button v-if="photos.length > 1" type="button" :aria-label="__('Next image')" @click="step(1)">→</button>
						<a :href="safeUrl(current.file_url)" target="_blank" rel="noopener" class="underline" :data-testid="scope + '-photo-open'">{{ __('Open in new tab') }}</a>
						<button type="button" :data-testid="scope + '-photo-close'" @click="close">{{ __('Close') }}</button>
					</div>
				</div>
			</template>
		</Dialog>
	</div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Dialog } from 'frappe-ui'
import { safeUrl } from '@/utils/safeUrl'

const props = defineProps({
	rows: { type: Array, required: true },
	scope: { type: String, required: true },
})
const photos = computed(() => props.rows.filter(row =>
	row.file_url && /\.(bmp|gif|heic|heif|jpe?g|png|tiff?|webp)$/i.test(row.file_name)
))
const selected = ref(null)
const failed = ref(false)
const index = computed(() => photos.value.findIndex(photo => photo.name === selected.value))
const current = computed(() => photos.value[index.value])
watch(current, () => { failed.value = false })

function close() {
	selected.value = null
}

function step(delta) {
	const count = photos.value.length
	selected.value = photos.value[(index.value + delta + count) % count].name
}
</script>
