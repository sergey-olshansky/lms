import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import QuizGradingProgress from '@/components/Assessment/QuizGradingProgress.vue'
import { call } from 'frappe-ui'

vi.mock('frappe-ui', () => ({ call: vi.fn() }))

const initial = {
	submission: 'attempt',
	score: 1,
	score_out_of: 2,
	percentage: 50,
	review_status: 'pending_review' as const,
	rows: [
		{ number: 12, status: 'auto', marks: 1, total: 1 },
		{ number: 29, status: 'pending', marks: 0, total: 1 },
	],
}

afterEach(() => {
	vi.useRealTimers()
	vi.clearAllMocks()
})

it('shows manual review immediately without any spinner or polling', async () => {
	vi.useFakeTimers()
	const manual = {
		...initial, rows: [initial.rows[0], { ...initial.rows[1], status: 'manual' }],
	}
	const wrapper = mount(QuizGradingProgress, { props: { submission: 'attempt', initial: manual } })
	expect(wrapper.text()).toContain('1 из 2 баллов')
	expect(wrapper.text()).toContain('Учитель должен проверить задания 29')
	expect(wrapper.text()).not.toContain('ИИ')
	expect(wrapper.findAll('.animate-spin')).toHaveLength(0)
	await vi.advanceTimersByTimeAsync(601000)
	expect(call).not.toHaveBeenCalled()
	wrapper.unmount()
})

it('preserves automatic credit and shows only one pending spinner in the list', async () => {
	vi.useFakeTimers()
	vi.mocked(call).mockResolvedValueOnce(initial).mockResolvedValueOnce({
		...initial, rows: [initial.rows[0], { ...initial.rows[1], status: 'manual' }],
	})
	const wrapper = mount(QuizGradingProgress, { props: { submission: 'attempt', initial } })
	await flushPromises()
	expect(wrapper.text()).toContain('1 из 2 баллов')
	expect(wrapper.findAll('.grid .animate-spin')).toHaveLength(1)
	expect(wrapper.text()).not.toContain('ИИ')
	expect(wrapper.find('button').exists()).toBe(false)
	expect(wrapper.get('progress').attributes('value')).toBe('1')
	await vi.advanceTimersByTimeAsync(3000)
	expect(wrapper.text()).toContain('Учитель должен проверить задания 29')
	expect(wrapper.text()).toContain('1 из 2 баллов')
	expect(wrapper.findAll('.animate-spin')).toHaveLength(0)
	await vi.advanceTimersByTimeAsync(6000)
	expect(call).toHaveBeenCalledTimes(2)
	wrapper.unmount()
})

it('updates the displayed score when AI accepts a written answer', async () => {
	vi.mocked(call).mockResolvedValueOnce({
		...initial, score: 2, review_status: 'final',
		rows: [initial.rows[0], { ...initial.rows[1], status: 'accepted', marks: 1 }],
	})
	const wrapper = mount(QuizGradingProgress, { props: { submission: 'attempt', initial } })
	await flushPromises()
	expect(wrapper.text()).toContain('2 из 2 баллов')
	expect(wrapper.text()).toContain('Зачтено')
	expect(wrapper.text()).not.toContain('Учитель должен')
	wrapper.unmount()
})
