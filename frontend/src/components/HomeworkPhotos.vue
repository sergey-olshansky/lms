<template>
	<div
		v-if="photos.length"
		class="flex flex-wrap gap-2"
		:class="!compact && 'px-4 py-3'"
		:data-testid="scope + '-gallery'"
	>
		<div v-for="photo in photos" :key="photo.name" class="relative">
			<button
				type="button"
				class="block overflow-hidden rounded-6 border border-outline-gray-2 hover:border-outline-gray-5 focus-visible:ring-2 focus-visible:ring-outline-teal-5"
				:aria-label="
					__('Open photo {0}').format(photo.file_name) +
					(badges[photo.name]
						? ' · ' + badges[photo.name].map((b) => b.label).join(', ')
						: '')
				"
				:data-testid="scope + '-photo-' + photo.name"
				@click="openPhoto(photo)"
			>
				<img
					:src="safeUrl(photo.file_url)"
					:alt="photo.file_name"
					class="object-cover"
					:class="reviews ? 'size-24' : 'size-20'"
					loading="lazy"
				/>
			</button>
			<div
				v-if="badges[photo.name]"
				class="pointer-events-none absolute inset-x-1 top-1 flex max-h-[88px] flex-wrap justify-end gap-1 overflow-y-auto"
			>
				<button
					v-for="badge in badges[photo.name]"
					:key="badge.name"
					type="button"
					class="pointer-events-auto grid size-6 place-items-center rounded-full border border-outline-gray-1 text-base font-semibold leading-none shadow-sm focus-visible:outline-offset-[-3px]"
					:class="badge.color"
					:title="badge.label"
					:aria-label="photo.file_name + ' · ИИ · ' + badge.label"
					@click="openPhoto(photo, badge.name)"
				>
					{{ badge.symbol }}
				</button>
			</div>
		</div>
		<Dialog
			v-if="current"
			:open="true"
			size="4xl"
			:title="current.file_name"
			@update:open="close"
		>
			<template #default>
				<div
					:data-testid="scope + '-photo-lightbox'"
					autofocus
					tabindex="0"
					role="group"
					:aria-label="current.file_name"
					class="rounded-5 focus-visible:outline-offset-4"
					@keydown.left.prevent="step(-1)"
					@keydown.right.prevent="step(1)"
				>
					<div
						:key="current.name"
						:class="
							notes?.length &&
							'grid max-h-[65vh] gap-4 overflow-auto md:grid-cols-2'
						"
					>
						<img
							:src="safeUrl(current.file_url)"
							:alt="current.file_name"
							class="mx-auto max-w-full object-contain"
							:class="[
								notes?.length
									? 'max-h-[55vh] md:sticky md:top-0 md:max-h-[65vh]'
									: 'max-h-[70vh]',
								selectedAnswer && 'order-last md:order-first',
							]"
							:data-testid="scope + '-photo-full'"
							@error="failed = true"
						/>
						<ReviewNotes
							v-if="notes?.length"
							inline
							:items="notes"
							@saved="$emit('saved')"
						/>
					</div>
					<p v-if="failed" class="text-center text-sm">
						{{ __('Preview unavailable. Download the file to view it.') }}
					</p>
					<div
						class="mt-3 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-sm"
					>
						<button
							v-if="photos.length > 1"
							class="size-8 rounded-5 bg-surface-gray-2"
							type="button"
							:aria-label="__('Previous image')"
							@click="step(-1)"
						>
							←
						</button>
						<span v-if="photos.length > 1" aria-live="polite"
							>{{ index + 1 }} / {{ photos.length }}</span
						>
						<button
							v-if="photos.length > 1"
							class="size-8 rounded-5 bg-surface-gray-2"
							type="button"
							:aria-label="__('Next image')"
							@click="step(1)"
						>
							→
						</button>
						<a
							:href="safeUrl(current.file_url)"
							v-external
							class="underline"
							:data-testid="scope + '-photo-open'"
							>Открыть оригинал</a
						>
						<a
							v-if="reviews"
							:href="safeUrl(current.file_url)"
							:download="current.file_name"
							class="underline"
							>{{ __('Download') }}</a
						>
						<button
							type="button"
							:data-testid="scope + '-photo-close'"
							@click="close"
						>
							{{ __('Close') }}
						</button>
					</div>
				</div>
			</template>
		</Dialog>
	</div>
	<div
		v-for="file in documents"
		:key="file.name"
		class="flex items-center gap-3 text-sm"
		:class="!compact && 'px-4 py-2'"
	>
		<span class="lucide-file size-4 shrink-0" aria-hidden="true" />
		<a
			:href="safeUrl(file.file_url)"
			:download="file.file_name"
			class="truncate underline"
			>{{ file.file_name }}</a
		>
		<ReviewNotes
			v-if="reviews?.[file.name]"
			:items="reviews[file.name]"
			@saved="$emit('saved')"
		/>
	</div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Dialog } from 'frappe-ui'
import ReviewNotes from './Assessment/ReviewNotes.vue'
import { isPhoto, verdicts } from '@/utils/solutionReview'
import { safeUrl } from '@/utils/safeUrl'

const props = defineProps({
	rows: { type: Array, required: true },
	scope: { type: String, required: true },
	reviews: Object,
	compact: Boolean,
	includeDocuments: Boolean,
})
const photos = computed(() => props.rows.filter(isPhoto))
const documents = computed(() =>
	props.includeDocuments ? props.rows.filter((row) => !isPhoto(row)) : [],
)
const selected = ref(null)
const selectedAnswer = ref(null)
function openPhoto(photo, row = null) {
	selectedAnswer.value = row
	selected.value = photo.name
}
const failed = ref(false)
const index = computed(() =>
	photos.value.findIndex((photo) => photo.name === selected.value),
)
const current = computed(() => photos.value[index.value])
defineEmits(['saved'])
const notes = computed(() => {
	const rows = props.reviews?.[current.value?.name]
	const answer = rows?.find((row) => row.name === selectedAnswer.value)
	return answer ? [answer] : rows
})
const badges = computed(() => {
	const map = Object.create(null)
	for (const photo of photos.value) {
		const rows = props.reviews?.[photo.name]
		if (!rows?.length) continue
		map[photo.name] = rows.map((row) => {
			const info = verdicts[row.ai_decision] || verdicts.manual
			return {
				...info,
				name: row.name,
				label: (row.number ? '№ ' + row.number + ' · ' : '') + info.label,
			}
		})
	}
	return map
})
watch(current, () => {
	failed.value = false
})

function close() {
	selected.value = null
}

function step(delta) {
	const count = photos.value.length
	openPhoto(photos.value[(index.value + delta + count) % count])
}
</script>
