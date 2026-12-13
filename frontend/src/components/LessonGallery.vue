<template>
	<div class="space-y-5" role="group" :aria-label="__('Lesson images')">
		<button
			v-for="(url, i) in images"
			:key="i"
			type="button"
			class="block w-full cursor-zoom-in rounded-7"
			:aria-label="__('Enlarge image') + ' ' + (i + 1)"
			@click="open(i)"
		>
			<img
				class="block w-full rounded-7"
				:src="safeUrl(url)"
				:alt="__('Lesson images') + ' ' + (i + 1)"
				:loading="i === 0 ? 'eager' : 'lazy'"
			/>
		</button>
		<dialog
			ref="viewer"
			:aria-label="__('Lesson images')"
			@keydown.left.prevent="step(-1)"
			@keydown.right.prevent="step(1)"
			class="m-auto h-full max-h-full w-full max-w-full bg-surface-base p-0"
			@close="active = false"
		>
			<div
				class="sticky start-0 top-0 z-10 flex items-center justify-center gap-3 bg-surface-base p-2"
			>
				<button
					v-if="images.length > 1"
					type="button"
					class="p-2"
					:aria-label="__('Previous image')"
					@click="step(-1)"
				>
					<ChevronLeft />
				</button>
				<span aria-live="polite">{{ label }}</span>
				<button
					v-if="images.length > 1"
					type="button"
					class="p-2"
					:aria-label="__('Next image')"
					@click="step(1)"
				>
					<ChevronRight />
				</button>
				<button
					type="button"
					class="p-2"
					:aria-label="__('Zoom')"
					@click="large = !large"
				>
					<ZoomIn />
				</button>
				<button
					type="button"
					class="p-2"
					:aria-label="__('Close')"
					@click="viewer?.close()"
				>
					<X />
				</button>
			</div>
			<img
				:src="safeUrl(images[index])"
				:alt="label"
				v-if="active"
				class="mx-auto"
				@touchstart.passive="startSwipe"
				@touchend.passive="swipe"
				:class="
					large
						? 'w-[180%] max-w-none cursor-zoom-out'
						: 'w-full cursor-zoom-in'
				"
				@click="large = !large"
			/>
		</dialog>
	</div>
</template>
<script setup lang="ts">
import { safeUrl } from '@/utils/safeUrl'
import { computed, ref } from 'vue'
import { ChevronLeft, ChevronRight, ZoomIn, X } from 'lucide-vue-next'
const props = defineProps<{ images: string[] }>()
const viewer = ref<HTMLDialogElement>()
const index = ref(0),
	large = ref(false)
const label = computed(
	() => String(index.value + 1) + ' / ' + props.images.length,
)
const active = ref(false)
let start: Touch | undefined
function open(i: number) {
	index.value = i
	large.value = false
	active.value = true
	viewer.value?.showModal()
	viewer.value?.scrollTo?.(0, 0)
}
function step(delta: number) {
	if (props.images.length < 2) return
	index.value =
		(index.value + delta + props.images.length) % props.images.length
	large.value = false
	viewer.value?.scrollTo?.(0, 0)
}
function startSwipe(e: TouchEvent) {
	start = e.touches.length === 1 && !large.value ? e.touches[0] : undefined
}
function swipe(e: TouchEvent) {
	if (!start) return
	const dx = e.changedTouches[0].clientX - start.clientX
	const dy = e.changedTouches[0].clientY - start.clientY
	start = undefined
	if (Math.abs(dx) > Math.max(48, Math.abs(dy))) step(dx < 0 ? 1 : -1)
}
</script>
