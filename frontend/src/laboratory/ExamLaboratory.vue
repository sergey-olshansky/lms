<template>
	<Laboratory :key="exam" :exam="exam" @exam="exam = $event" />
</template>
<script>
const exams = new WeakMap()
</script>
<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import Laboratory from './Laboratory.vue'

const visit = useRouter().currentRoute.value
const exam = exams.get(visit) ?? ref('ege')
exams.set(visit, exam)
</script>
