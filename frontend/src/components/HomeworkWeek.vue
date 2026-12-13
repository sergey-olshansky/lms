<template>
	<section
		class="week mx-4 mb-4 rounded-7 border border-outline-gray-2 p-4 md:mx-6"
		aria-live="polite"
	>
		<div class="flex flex-wrap items-center justify-between gap-2">
			<h2 class="text-base font-semibold">{{ __('My week') }}</h2>
			<div class="flex items-center gap-2 text-sm">
				<Button
					:aria-label="__('Previous week')"
					:disabled="offset <= -52"
					@click="emit('update:offset', offset - 1)"
					><template #icon><ChevronLeft class="size-4" /></template
				></Button>
				<span>{{ date(week.start) }} – {{ date(week.end) }}</span>
				<Button
					:aria-label="__('Next week')"
					:disabled="offset === 0"
					@click="emit('update:offset', offset + 1)"
					><template #icon><ChevronRight class="size-4" /></template
				></Button>
			</div>
		</div>
		<div
			v-if="week.total"
			class="mt-3 grid items-center gap-4 text-sm sm:grid-cols-2"
		>
			<div>
				<div class="mb-2 flex items-center justify-between gap-2">
					<span
						>{{ __('Submitted') }} {{ week.submitted }} / {{ week.total }}</span
					>
					<b class="text-lg"
						>{{
							week.submitted === week.total
								? 100
								: Math.min(99, Math.round((week.submitted * 100) / week.total))
						}}%</b
					>
				</div>
				<div
					class="h-2 overflow-hidden rounded-full bg-surface-gray-3"
					role="progressbar"
					:aria-label="__('Submitted')"
					:aria-valuenow="week.submitted"
					:aria-valuemax="week.total"
				>
					<div
						class="h-full rounded-full bg-surface-teal-7"
						:style="{ width: (week.submitted * 100) / week.total + '%' }"
					/>
				</div>
			</div>
			<div v-if="week.next" class="min-w-0">
				<p class="font-medium">
					{{ __('Left to submit') }} · {{ week.total - week.submitted }}
				</p>
				<button
					class="flex items-center gap-2 text-start text-ink-teal-7 hover:underline"
					@click="emit('open', week.next)"
				>
					<span class="min-w-0 break-words">{{ week.next.title }}</span
					><ArrowRight class="size-4 shrink-0" />
				</button>
			</div>
			<b v-else class="text-ink-teal-7">{{ __('All homework submitted!') }}</b>
		</div>
		<p v-else class="mt-2 text-sm text-ink-gray-6">
			{{ __('No homework due this week.') }}
		</p>
		<p class="mt-2 text-xs text-ink-gray-6">
			{{
				__(
					'All deadlines this week, including work under review. Board filters do not affect this summary.'
				)
			}}
		</p>
	</section>
</template>
<script setup lang="ts">
import { Button } from 'frappe-ui'
import { ChevronLeft, ChevronRight, ArrowRight } from 'lucide-vue-next'
type Task = { name: string; title: string }
defineProps<{
	week: {
		start: string
		end: string
		submitted: number
		total: number
		next: Task | null
	}
	offset: number
}>()
const emit = defineEmits<{ 'update:offset': [number]; open: [Task] }>()
const date = (s: string) =>
	new Intl.DateTimeFormat(document.documentElement.lang || undefined, {
		day: 'numeric',
		month: 'short',
		timeZone: 'UTC',
	}).format(new Date(s))
</script>
<style scoped>
.week {
	background: linear-gradient(
		100deg,
		var(--surface-base) 42%,
		var(--surface-teal-1)
	);
}
</style>
