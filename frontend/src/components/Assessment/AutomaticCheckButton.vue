<template>
	<button
		type="button"
		:class="compact ? 'hw-link' : 'inline-flex min-h-8 items-center gap-2 rounded-5 bg-surface-red-7 px-3 py-2 font-medium text-ink-base hover:bg-surface-red-8 active:bg-surface-red-9 disabled:opacity-60'"
	>
		<span v-if="!compact" class="lucide-list-checks size-4" aria-hidden="true" />
		{{ sending ? 'Добавляем в очередь…' : compact ? 'Автопроверка' : 'Проверить автоматически' }}
	</button>
</template>

<script setup lang="ts">
defineProps<{ sending?: boolean; compact?: boolean }>()
</script>
