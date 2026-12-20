<template>
	<div class="flex flex-wrap items-center gap-x-3 text-xs text-ink-gray-6">
		<span role="status">
			<template v-if="remaining != null">
				<span class="inline-block">Занято {{ quotaSize(used) }} из {{ quotaSize(quota) }}</span>
				<span class="inline-block">· Свободно {{ quotaSize(remaining) }}</span>
			</template>
			<template v-else>Не удалось уточнить свободное место.</template>
		</span>
		<button type="button" class="inline-flex min-h-8 items-center gap-1 font-medium text-ink-gray-8 hover:underline disabled:opacity-50"
			data-testid="recalculate-quota" :disabled="busy" @click="$emit('refresh')">
			<span class="lucide-refresh-cw size-3.5" aria-hidden="true" />
			Пересчитать
		</button>
	</div>
</template>

<script setup lang="ts">
import { quotaSize } from '@/composables/useSolutionAttachments'
defineProps<{ used?: number; quota?: number; remaining: number | null; busy: boolean }>()
defineEmits<{ refresh: [] }>()
</script>
