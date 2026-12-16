import { flushPromises, mount } from '@vue/test-utils'
import { call } from 'frappe-ui'
import { afterEach, expect, it, vi } from 'vitest'
import LearnerCheck from '@/components/Assessment/LearnerCheck.vue'

vi.mock('frappe-ui', () => ({ call: vi.fn() }))

afterEach(() => {
	vi.useRealTimers()
	vi.resetAllMocks()
})

it('offers one red automatic check, blocks double clicks and only returns totals', async () => {
	vi.useFakeTimers()
	vi.mocked(call)
		.mockResolvedValueOnce({ state: 'ready' })
		.mockResolvedValueOnce({ state: 'running', started: true })
		.mockResolvedValueOnce({
			state: 'unchanged',
			retry_after: 851,
			message: 'Верно — 2',
		})
	const wrapper = mount(LearnerCheck, { props: { assignment: 'hw' } })
	await flushPromises()
	const button = wrapper.get('button')
	expect(button.text()).toBe('Проверить автоматически')
	expect(button.classes()).toContain('bg-surface-red-7')
	expect(wrapper.text()).toContain('15 минут')
	await Promise.all([button.trigger('click'), button.trigger('click')])
	await flushPromises()
	expect(call).toHaveBeenCalledTimes(2)
	expect(call).toHaveBeenLastCalledWith('lms.lms.quiz_ai.learner.start', {
		assignment: 'hw',
	})
	expect(wrapper.text()).toContain('Идёт автоматическая проверка')
	await vi.advanceTimersByTimeAsync(4000)
	expect(wrapper.text()).toContain('Верно — 2')
	expect(wrapper.find('button').exists()).toBe(false)
	expect(wrapper.emitted('updated')).toHaveLength(1)
	wrapper.unmount()
})

it('rechecks the server when a new photo arrives and the cooldown expires', async () => {
	vi.useFakeTimers()
	vi.mocked(call)
		.mockResolvedValueOnce({ state: 'unchanged', retry_after: 700 })
		.mockResolvedValueOnce({ state: 'cooldown', retry_after: 61 })
		.mockResolvedValueOnce({ state: 'ready' })
	const wrapper = mount(LearnerCheck, {
		props: { assignment: 'hw', revision: 'a' },
	})
	await flushPromises()
	expect(wrapper.text()).toContain('после добавления нового решения')
	await wrapper.setProps({ revision: 'a,b' })
	await flushPromises()
	expect(wrapper.get('button').attributes('disabled')).toBeDefined()
	expect(wrapper.text()).toContain('2 мин.')
	await vi.advanceTimersByTimeAsync(60000)
	expect(wrapper.text()).toContain('1 мин.')
	await vi.advanceTimersByTimeAsync(1000)
	expect(wrapper.get('button').attributes('disabled')).toBeUndefined()
	expect(call).toHaveBeenLastCalledWith('lms.lms.quiz_ai.learner.status', {
		assignment: 'hw',
	})
	wrapper.unmount()
})

it('never sends a grade, scope override or teacher request from a quiz', async () => {
	vi.mocked(call)
		.mockResolvedValueOnce({ state: 'ready' })
		.mockResolvedValueOnce({ state: 'running', started: true })
	const wrapper = mount(LearnerCheck, { props: { submission: 'test' } })
	await flushPromises()
	await wrapper.get('button').trigger('click')
	await flushPromises()
	expect(call).toHaveBeenLastCalledWith('lms.lms.quiz_ai.learner.start', {
		submission: 'test',
	})
	expect(wrapper.emitted('updated')).toHaveLength(1)
	wrapper.unmount()
})

it('keeps the compact homework action secondary and starts the same check once', async () => {
	vi.mocked(call)
		.mockResolvedValueOnce({ state: 'ready' })
		.mockResolvedValueOnce({ state: 'running', started: true })
	const wrapper = mount(LearnerCheck, { props: { assignment: 'hw', compact: true } })
	await flushPromises()
	const button = wrapper.get('button')
	expect(button.text()).toBe('Автопроверка')
	expect(button.classes()).toContain('hw-link')
	expect(wrapper.text()).toContain('15 минут')
	await Promise.all([button.trigger('click'), button.trigger('click')])
	await flushPromises()
	expect(call).toHaveBeenCalledTimes(2)
	expect(call).toHaveBeenLastCalledWith('lms.lms.quiz_ai.learner.start', {
		assignment: 'hw',
	})
	expect(wrapper.text()).toContain('Идёт автоматическая проверка')
	wrapper.unmount()
})
