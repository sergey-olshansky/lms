<template>
	<div
		class="space-y-2"
		role="group"
		:aria-label="__('Lesson images')"
		@keydown.left.prevent="step(-1)"
		@keydown.right.prevent="step(1)"
	>
		<button
			type="button"
			class="relative block w-full rounded-7 bg-surface-gray-1"
			:aria-label="__('Enlarge image')"
			@click="open"
			@touchstart.passive="start = $event.touches[0].clientX"
			@touchend.passive="swipe"
		>
			<img
				class="block w-full rounded-7 overflow-hidden object-contain"
				:class="{ 'max-h-[55vh]': images.length > 1 }"
				:src="safeUrl(images[index])"
				:alt="label"
			/>
			<Maximize2
				class="absolute end-2 top-2 size-7 rounded-4 bg-surface-base p-1 text-ink-gray-8"
			/>
		</button>
		<div
			v-if="images.length > 1"
			class="flex items-center justify-between gap-2"
		>
			<button
				type="button"
				class="rounded-5 bg-surface-gray-2 p-2"
				:aria-label="__('Previous image')"
				@click="step(-1)"
			>
				<ChevronLeft class="size-5" />
			</button>
			<div class="flex min-w-0 flex-wrap justify-center gap-1">
				<button
					v-for="(url, i) in images"
					:key="i"
					type="button"
					:aria-pressed="index === i"
					class="overflow-hidden rounded-4 border-2"
					:class="i === index ? 'border-outline-teal-5' : 'border-transparent'"
					@click="index = i"
				>
					<img
						loading="lazy"
						:src="safeUrl(url)"
						:alt="String(i + 1)"
						class="h-10 w-12 object-cover"
					/>
				</button>
			</div>
			<span
				aria-live="polite"
				class="whitespace-nowrap text-xs text-ink-gray-7"
				>{{ label }}</span
			>
			<button
				type="button"
				class="rounded-5 bg-surface-gray-2 p-2"
				:aria-label="__('Next image')"
				@click="step(1)"
			>
				<ChevronRight class="size-5" />
			</button>
		</div>
		<dialog
			ref="viewer"
			class="m-auto h-full max-h-full w-full max-w-full bg-surface-base p-0"
			@close="large = false"
		>
			<div
				class="sticky top-0 z-10 flex items-center justify-center gap-3 bg-surface-base p-2"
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
				<span>{{ label }}</span>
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
				class="mx-auto object-contain"
				:class="
					large
						? 'w-[180%] max-w-none cursor-zoom-out'
						: 'h-[85dvh] w-full cursor-zoom-in'
				"
				@click="large = !large"
			/>
		</dialog>
	</div>
</template>
<script setup lang="ts">
import { safeUrl } from '@/utils/safeUrl'
import { computed, ref } from 'vue'
import {
	ChevronLeft,
	ChevronRight,
	Maximize2,
	ZoomIn,
	X,
} from 'lucide-vue-next'
const props = defineProps<{ images: string[] }>()
const viewer = ref<HTMLDialogElement>()
const index = ref(0),
	large = ref(false)
const label = computed(
	() => String(index.value + 1) + ' / ' + props.images.length
)
let start = 0
function open() {
	viewer.value?.showModal()
}
function step(delta: number) {
	index.value =
		(index.value + delta + props.images.length) % props.images.length
	large.value = false
	viewer.value?.scrollTo?.(0, 0)
}
function swipe(e: TouchEvent) {
	const distance = e.changedTouches[0].clientX - start
	if (Math.abs(distance) > 48) step(distance < 0 ? 1 : -1)
}
</script>
