<template>
	<div v-if="open" class="hw-ui hw-step">
		<div class="hw-split hw-top">
			<button class="hw-link" type="button" data-testid="homework-step-back" @click="$emit('update:open', false)">
				<span class="lucide-arrow-left size-4" aria-hidden="true" />{{ __('Back') }}
			</button>
			<slot name="header-action" />
		</div>
		<main class="hw-ui hw-form">
			<h1>{{ title }}</h1>
			<slot />
			<slot name="actions" />
		</main>
	</div>
</template>

<script setup>
import '@/styles/homework.css'
defineProps({ open: Boolean, title: { type: String, required: true } })
defineEmits(['update:open'])
</script>

<style scoped>
.hw-step { width: 100%; min-width: 0; height: 100%; overflow-y: auto }
.hw-top { padding: 8px 24px; min-height: 48px; border-bottom: var(--hw-line) }
.hw-form { margin-inline: auto; max-width: 784px; padding: 32px 24px 64px }
@media (max-width: 640px) {
	.hw-top { padding-inline: 16px }
	.hw-form { padding: 24px 16px 64px }
}
</style>
