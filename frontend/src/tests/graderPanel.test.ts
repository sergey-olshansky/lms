import { flushPromises, mount } from '@vue/test-utils'
import { call } from 'frappe-ui'
import { expect, it, vi } from 'vitest'
import GraderPanel from '@/components/Assessment/GraderPanel.vue'

vi.mock('frappe-ui', () => ({ call: vi.fn() }))

it('starts all homework tests in one click without technical identifiers', async () => {
	const panel = {
		enabled: true,
		occupied: 2,
		items: [],
		report: {},
		choices: [
			{ quiz: 'one', name: 'B', title: 'Арены' },
			{ quiz: 'two', name: 'C', title: 'Алканы' },
		],
	}
	vi.mocked(call).mockResolvedValue(panel)
	const wrapper = mount(GraderPanel, { props: { assignment: 'work' } })
	await flushPromises()
	expect(wrapper.text()).toContain('Проверить всё с ИИ')
	expect(wrapper.find('select').exists()).toBe(false)
	vi.mocked(call).mockResolvedValueOnce({ started: 2 })
	await wrapper.get('button').trigger('click')
	await flushPromises()
	expect(call).toHaveBeenCalledWith('lms.lms.quiz_ai.runs.start', {
		assignment: 'work',
	})
	expect(wrapper.emitted('updated')).toHaveLength(1)
	wrapper.unmount()
})

it('shows the scoped queue and disables duplication of a running test', async () => {
	vi.mocked(call).mockResolvedValue({
		enabled: true,
		occupied: 10,
		report: {},
		items: [
			{
				submission: 'A',
				student: 'Ученица',
				title: 'Арены',
				stage: 'queued',
				position: 3,
			},
		],
		choices: [{ quiz: 'one', name: 'A', busy: true }],
	})
	const wrapper = mount(GraderPanel, {
		props: { submission: 'A' },
		global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } },
	})
	await flushPromises()
	const queue = wrapper.get('button')
	expect(wrapper.text()).not.toContain('Проверить этот тест с ИИ')
	await queue.trigger('click')
	await flushPromises()
	expect(wrapper.text()).toContain('место 3')
	wrapper.unmount()
})

it('checks only the open attempt directly from the test', async () => {
	vi.mocked(call).mockResolvedValue({
		enabled: true,
		occupied: 0,
		items: [],
		report: {},
		choices: [{ quiz: 'one', name: 'internal-id', busy: false }],
	})
	const wrapper = mount(GraderPanel, { props: { submission: 'internal-id' } })
	await flushPromises()
	expect(wrapper.text()).toContain('Проверить этот тест с ИИ')
	expect(wrapper.text()).not.toContain('internal-id')
	await wrapper.get('button').trigger('click')
	await flushPromises()
	expect(call).toHaveBeenCalledWith('lms.lms.quiz_ai.runs.start', {
		submission: 'internal-id',
	})
	wrapper.unmount()
})

it('starts homework without a test attempt when there are loose files', async () => {
	vi.mocked(call).mockResolvedValue({
		enabled: true,
		shared_count: 2,
		choices: [],
		items: [],
		report: {},
	})
	const wrapper = mount(GraderPanel, { props: { assignment: 'work' } })
	await flushPromises()
	expect(wrapper.text()).toContain('Проверить всё с ИИ')
	expect(wrapper.text()).not.toContain('Файлы')
	await wrapper.get('button.grade-action').trigger('click')
	await flushPromises()
	expect(call).toHaveBeenCalledWith('lms.lms.quiz_ai.runs.start', {
		assignment: 'work',
	})
	wrapper.unmount()
})

it('keeps the work busy between the last quiz and the remaining solutions', async () => {
	vi.mocked(call).mockResolvedValue({
		enabled: true,
		shared_count: 2,
		choices: [],
		items: [{ assignment: 'work', stage: 'homework', seconds: 599 }],
	})
	const wrapper = mount(GraderPanel, { props: { assignment: 'work' } })
	await flushPromises()
	expect(wrapper.text()).toContain('Проверка домашней работы')
	expect(wrapper.find('button.grade-action').exists()).toBe(false)
	wrapper.unmount()
})
