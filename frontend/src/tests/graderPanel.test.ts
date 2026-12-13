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
	expect(wrapper.text()).toContain('Проверить автоматически')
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
	expect(wrapper.text()).not.toContain('Проверить автоматически')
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
	expect(wrapper.text()).toContain('Проверить автоматически')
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
	expect(wrapper.text()).toContain('Проверить автоматически')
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

it('keeps the result visible when an uncertain task is eligible for another run', async () => {
	const panel = {
		enabled: true,
		occupied: 0,
		items: [],
		choices: [{ name: 'A', busy: false }],
		last_state: 'done',
		submission_modified: 'v1',
		report: {
			one: { number: 1, ai_decision: 'manual' },
			two: { number: 2, ai_decision: 'accepted' },
		},
	}
	vi.mocked(call).mockResolvedValue(panel)
	const wrapper = mount(GraderPanel, { props: { submission: 'A' } })
	await flushPromises()
	expect(wrapper.get('[role="status"]').text()).toContain('Верно — № 2')
	expect(wrapper.get('[role="status"]').text()).toContain(
		'Оцените вручную — № 1',
	)
	expect(wrapper.get('.grade-retry').text()).toContain('Проверить автоматически')
	vi.mocked(call).mockResolvedValueOnce({
		...panel,
		submission_modified: 'v2',
		choices: [],
		report: { ...panel.report, one: { number: 1, ai_decision: 'rejected' } },
	})
	window.dispatchEvent(new Event('focus'))
	await flushPromises()
	expect(wrapper.get('[role="status"]').text()).toContain('Неверно — № 1')
	expect(wrapper.emitted('updated')).toHaveLength(1)
	expect(wrapper.find('.grade-retry').exists()).toBe(false)
	wrapper.unmount()
})

it('counts answers once across all sheets and skips teacher overrides', async () => {
	vi.mocked(call).mockResolvedValue({
		enabled: true,
		items: [],
		choices: [],
		last_state: 'done',
		shared_count: 2,
	})
	const results = [
		{ ai_decision: 'accepted', files: [{ name: 'A' }, { name: 'B' }] },
		{ ai_decision: 'manual' },
		{ ai_decision: 'manual', overridden: true },
	]
	const wrapper = mount(GraderPanel, { props: { assignment: 'work', results } })
	await flushPromises()
	expect(wrapper.get('[role="status"]').text()).toBe(
		'Проверка ИИ завершена · Верно — 1 · Оцените вручную — 1',
	)
	wrapper.unmount()
})

it('requires a new review after the marking guide changes', async () => {
	vi.mocked(call).mockResolvedValue({
		enabled: true,
		shared_count: 1,
		choices: [],
		items: [],
		last_state: 'done',
	})
	const wrapper = mount(GraderPanel, {
		props: { assignment: 'work', stale: true, results: [{ ai_decision: 'accepted' }] },
	})
	await flushPromises()
	expect(wrapper.text()).toContain('Проверьте работу заново')
	expect(wrapper.text()).not.toContain('завершена')
	expect(wrapper.text()).toContain('Проверить автоматически')
	wrapper.unmount()
})
