<template>
	<span class="student-avatar">
		<span aria-hidden="true">{{ name?.[0] || '—' }}</span>
		<span
			v-if="stars"
			class="stars"
			:data-stars="stars"
			role="img"
			:aria-label="stars === 1 ? '1 звезда' : stars + ' звезды'"
			>{{ '★'.repeat(stars) }}</span
		>
	</span>
</template>

<script setup lang="ts">
defineProps<{ name?: string; stars?: number }>()
</script>

<style scoped>
.student-avatar {
	position: relative;
	background: var(--surface-blue-2);
	color: var(--ink-blue-7);
	border-radius: 50%;
	width: 34px;
	height: 34px;
	display: inline-grid;
	place-items: center;
	flex: none;
	font-size: 16px;
}
.stars {
	position: absolute;
	left: 50%;
	transform: translateX(-50%);
	bottom: -6px;
	color: #ba743f;
	font:
		12px/1 Arial,
		sans-serif;
	white-space: nowrap;
	-webkit-text-stroke: 2px var(--surface-base);
	paint-order: stroke fill;
}
.stars[data-stars='2'] {
	color: #8899ac;
}
.stars[data-stars='3'] {
	color: #df9b0a;
}
</style>
