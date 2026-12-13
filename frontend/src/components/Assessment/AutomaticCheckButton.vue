<template>
	<button
		type="button"
		class="inline-flex min-h-8 items-center gap-2 rounded-5 bg-surface-red-7 px-3 py-2 font-medium text-ink-base hover:bg-surface-red-8 active:bg-surface-red-9 disabled:opacity-60"
	>
		<span class="lucide-list-checks size-4" aria-hidden="true" />
		{{ sending ? 'Добавляем в очередь…' : 'Проверить автоматически' }}
	</button>
</template>

<script setup lang="ts">
defineProps<{ sending?: boolean }>()
</script>
