import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import Practice from '@/flashcards/Practice.vue'
import { answer, practice } from '@/flashcards/api'

vi.mock('frappe-ui', () => ({
	Button: { template: '<button><slot /></button>' },
	usePageMeta: vi.fn(),
}))
vi.mock('@/components/Layouts/pages/PageHeader.vue', () => ({
	default: { template: '<header />' },
}))
vi.mock('@/flashcards/api', () => ({
	answer: vi.fn(),
	practice: vi.fn(),
	message: () => 'Ошибка сети',
}))

const exercise = {
	name: 'sample',
	title: 'Альдегиды',
	instruction: 'Название',
	published: 1,
	version: '1',
	cards: [{ prompt: 'HCHO' }, { prompt: 'CH₃CHO' }],
}
const render = () =>
	mount(Practice, {
		props: { deck: exercise.name },
		global: { stubs: { RouterLink: true } },
	})
beforeEach(() => {
	vi.resetAllMocks()
	vi.mocked(practice).mockResolvedValue(exercise)
})
it('advances without a separate check, keeps feedback on the last card and repeats only errors', async () => {
	vi.mocked(answer)
		.mockResolvedValueOnce({
			result: 'typo',
			answers: ['формальдегид', 'муравьиный альдегид'],
		})
		.mockResolvedValueOnce({
			result: 'skipped',
			answers: ['ацетальдегид', 'уксусный альдегид'],
		})
	const page = render()
	await flushPromises()
	expect(page.get('#front').text()).toBe('HCHO')
	expect(page.text()).not.toContain('альдегид')
	await page.get('input').setValue('формалдегид')
	await page.get('form').trigger('submit')
	await flushPromises()
	expect(answer).toHaveBeenCalledWith(exercise, 0, 'формалдегид')
	expect(page.get('#front').text()).toBe('CH₃CHO')
	expect(page.get('input').element.value).toBe('')
	expect(page.get('.feedback').text()).toContain('Засчитано с опечаткой')
	expect(page.findAll('li').map((li) => li.text())).toEqual([
		'формальдегид',
		'муравьиный альдегид',
	])
	await page.get('form button[type=button]').trigger('click')
	await flushPromises()
	expect(answer).toHaveBeenLastCalledWith(exercise, 1, '')
	expect(page.get('h2').text()).toBe('Верно 1 из 2')
	expect(page.get('.feedback').text()).toContain('уксусный альдегид')
	await page.get('button').trigger('click')
	expect(page.text()).toContain('Карточка 1 из 1')
	expect(page.get('#front').text()).toBe('CH₃CHO')
	expect(page.find('.feedback').exists()).toBe(false)
})
it('keeps the input and position on a network failure', async () => {
	vi.mocked(answer).mockRejectedValueOnce(new Error())
	const page = render()
	await flushPromises()
	await page.get('input').setValue('ответ')
	await page.get('form').trigger('submit')
	await flushPromises()
	expect(page.get('[role=alert]').text()).toContain('Ошибка сети')
	expect(page.get('#front').text()).toBe('HCHO')
	expect(page.get('input').element.value).toBe('ответ')
})

it('resumes assigned cards in choice mode and shows every correct name', async () => {
	const hw = {
		...exercise,
		homework: 'hw1',
		results: ['wrong' as const],
		cards: [
			exercise.cards[0],
			{
				prompt: 'CH₃CHO',
				options: ['вода', 'ацетальдегид', 'уксусный альдегид'],
			},
		],
	}
	vi.mocked(practice).mockResolvedValue(hw)
	vi.mocked(answer).mockResolvedValue({
		result: 'exact',
		answers: ['ацетальдегид', 'уксусный альдегид'],
	})
	const page = mount(Practice, {
		props: { deck: exercise.name, homework: 'hw1' },
		global: { stubs: { RouterLink: true } },
	})
	await flushPromises()
	expect(page.get('#front').text()).toBe('CH₃CHO')
	expect(page.find('input[type=text]').exists()).toBe(false)
	expect(page.findAll('input[type=radio]')).toHaveLength(3)
	await page.findAll('input[type=radio]')[2].setValue()
	await page.get('form').trigger('submit')
	await flushPromises()
	expect(answer).toHaveBeenCalledWith(hw, 1, 'уксусный альдегид')
	expect(page.get('h2').text()).toBe('Верно 1 из 2')
	expect(page.text()).toContain('Передать на проверку')
	expect(page.findAll('li')).toHaveLength(2)
})
