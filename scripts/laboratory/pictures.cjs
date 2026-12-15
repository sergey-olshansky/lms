/** Offline only. Keep the compiled statements and their grading hashes intact.
 * The application serves these PNGs just like any other private bank asset. */
const { DatabaseSync } = require('node:sqlite')
const { createHash } = require('node:crypto')
const {
	readFileSync,
	copyFileSync,
	constants,
	linkSync,
	unlinkSync,
	existsSync,
	realpathSync,
} = require('node:fs')

const { resolve } = require('node:path')
const { chromium } = require('playwright-core')
const assert = require('node:assert/strict')
const hash = (data) => createHash('sha256').update(data).digest('hex')

function needsPicture({ label, html, uid }, original) {
	if (!html.replace(/<[^>]*>/g, '').trim() && html.includes('<img'))
		return false
	if (['1', '2', '3', '29', '30'].includes(String(label))) return false
	return (
		original.includes('.svg"') ||
		['14', '15', '16', '32'].includes(String(label)) ||
		/—→|←—|<span>\s*[→←]\s*<(span|em|strong)>/.test(html) ||
		/<(mover|munderover|mmultiscripts|mfenced|msubsup)\b/.test(original) ||
		(uid.startsWith('F-') &&
			/&gt;|\?(?:амино|пропил)|С<span>\?<\/span>С/.test(html))
	)
}

const css = `
* { box-sizing:border-box }
body { margin:0; background:white; color:#15191e; font:20px/1.42 Arial,sans-serif }
main { width:850px; padding:10px 14px; display:flow-root }
table {border-collapse:collapse; margin:4px 0}
td,th {padding:2px 6px;vertical-align:top}
td:first-child {padding-left:0}
td:last-child {padding-right:0}
td:has(>b:only-child){white-space:nowrap;vertical-align:middle}
p { margin:6px 0 }
td p { margin:4px 0 }
td:has(>p + p) {padding-right:22px}
img { vertical-align:middle; object-fit:contain; max-width:790px; height:auto }
td img {max-width:435px}
li {margin:3px 0}
ol,ul {list-style:none;padding-left:34px;margin:10px 0;counter-reset:choice}
li::before {counter-increment:choice;content:counter(choice) ")";float:left;margin-left:-32px;font-weight:bold}
sub,sup {font-size:72%;line-height:0}
.arr {display:inline-grid; grid-template-rows:1fr 2px 1fr;vertical-align:middle;margin:0 6px;
 min-width:38px;align-items:center;text-align:center;white-space:nowrap;font-size:85%;line-height:1.55}
.arr::after {content:"";grid-row:2;grid-column:1;border-top:2px solid currentColor}
.arr::before {content:"";grid-row:2;grid-column:1;width:8px;height:8px;justify-self:end;
 border-top:2px solid;border-right:2px solid;transform:rotate(45deg)}
.left::before {justify-self:start;transform:rotate(-135deg)}
.arr > * {grid-row:1;grid-column:1;padding:0 9px 5px}
.chain {white-space:nowrap;margin:9px 0}
.match {display:grid;grid-template-columns: auto auto;gap:24px;margin:9px 0}
.match > div > div:first-of-type {font-weight:bold;font-size:90%}
.match img {max-width:435px}
.apparatus {display:flex;align-items:end;gap:30px;text-align:center}
.apparatus img {max-height:300px;max-width:215px}
math {font-size:1.07em;font-family:"Times New Roman",serif}
mi {font-style:normal;text-transform:none}
mover, munderover {math-style:normal}
mover > mo, munderover > mo {min-width:2em}
`

// Runs in a network-isolated page. Use only the already compiled image bytes.
// Restore the MathML before rasterization, never send source markup to the site.
async function layout({ html, mathSource, label, uid, widths }) {
	const root = document.querySelector('main')
	root.style.removeProperty('width')
	root.innerHTML = html.replace(/<span>—+<\/span>→/g, '→')
	const compact = (el) => el.textContent.replace(/\s/g, '')
	if (mathSource) {
		const tpl = document.createElement('template')
		tpl.innerHTML = mathSource
		const src = tpl.content
		src
			.querySelectorAll(
				'script,style,select,button,textarea,iframe,input,object',
			)
			.forEach((el) => el.remove())
		const images = [...root.querySelectorAll('img')]
		const tags = src.querySelectorAll('img')
		if (tags.length !== images.length || compact(root) !== compact(src))
			throw Error('Math source mismatch ' + uid)
		src.querySelectorAll('*').forEach((el) => {
			for (const attr of Array.from(el.attributes))
				if (!['colspan', 'rowspan', 'stretchy'].includes(attr.name))
					el.removeAttribute(attr.name)
		})
		tags.forEach((el, i) => el.replaceWith(images[i]))
		root.replaceChildren(src)
		for (const arrow of root.querySelectorAll('mover > mo, munderover > mo')) {
			if (/[→←]/.test(arrow.textContent)) {
				arrow.setAttribute('stretchy', 'true')
				arrow.setAttribute('minsize', '2em')
			}
		}
	}
	// Repair broken symbols only in unambiguous source contexts.
	if (uid.startsWith('F-')) {
		const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
		while (walker.nextNode()) {
			const node = walker.currentNode
			if (['14', '17', '19'].includes(label))
				node.data = node.data.replace(/(?<![°℃\d])>(?!\s*\d+\s*°)/g, '→')
			node.data = node.data
				.replace(/C\?C/g, 'C≡C')
				.replace(/\?(?=амино|пропил)/g, '-')
			if (
				node.data === '?' &&
				node.parentElement.previousSibling?.textContent.endsWith('С') &&
				node.parentElement.nextSibling?.textContent.startsWith('С')
			)
				node.data = '≡'
		}
	}
	if (uid.startsWith('S-')) {
		const intro = root.firstElementChild
		if (
			intro?.matches('div') &&
			/^Тест из урока/.test(intro.textContent.trim()) &&
			!intro.querySelector('img,table,ol,ul')
		)
			intro.remove()
		for (const span of root.querySelectorAll('span')) {
			const node = span.firstChild
			if (
				node?.nodeType !== 3 ||
				!/^\s*(?:—*→|←—*)\s*$/.test(node.data) ||
				!span.firstElementChild
			)
				continue
			const arrow = document.createElement('span')
			arrow.className = node.data.includes('←') ? 'arr left' : 'arr'
			arrow.append(span.firstElementChild)
			node.replaceWith(arrow)
		}
		// Floated reaction products in the source precede the chain in DOM order.
		if (label === '32')
			for (const cell of root.querySelectorAll('td')) {
				const img = cell.querySelector('img')
				const line = [...cell.querySelectorAll('p')].find((p) =>
					/→\s*$/.test(p.textContent),
				)
				if (
					img &&
					line &&
					cell.querySelectorAll('img').length === 1 &&
					img.compareDocumentPosition(line) & Node.DOCUMENT_POSITION_FOLLOWING
				) {
					line.querySelectorAll('br').forEach((br) => br.remove())
					line.append(img)
				}
			}
		for (const row of root.querySelectorAll('tr')) {
			const first = row.cells[0]
			const lines = first?.querySelectorAll(':scope > p')
			if (
				lines?.length === 4 &&
				[...lines].every(
					(p) => p.querySelector('.arr') && /^X/i.test(p.textContent.trim()),
				) &&
				/^1\)/.test(row.cells[1]?.textContent.trim())
			) {
				lines.forEach((p, i) => p.prepend('АБВГ'[i] + ') '))
			}
		}
	}
	for (const table of root.querySelectorAll('table')) {
		if (
			/^(?:[АБВГД]{2,5}|XY)$/.test(compact(table)) &&
			!table.querySelector('img')
		)
			table.remove()
	}
	for (const p of root.querySelectorAll('p,div,table')) {
		if (!compact(p) && !p.querySelector('img,math')) p.remove()
	}
	// Preserve the two groups of matching choices on the same row.
	for (const div of root.querySelectorAll('div')) {
		const cols = [...div.children]
		if (
			cols.length >= 2 &&
			cols.every(
				(c) =>
					c.matches('div') &&
					c.querySelector('img') &&
					/^[АБВГ]\)$/.test(compact(c)),
			)
		) {
			div.className = 'apparatus'
		}
		if (
			cols.length === 2 &&
			cols.every((c) => c.matches('div')) &&
			/[АA]\)/.test(cols[0].textContent) &&
			/1\)/.test(cols[1].textContent)
		)
			div.className = 'match'
	}
	for (const p of root.querySelectorAll('p,li')) {
		if (/→|←/.test(p.textContent) || p.querySelector('.arr'))
			p.classList.add('chain')
	}
	for (const list of root.querySelectorAll('ol,ul')) {
		if (/^1[.)]/.test(list.firstElementChild?.textContent.trim()))
			list.replaceWith(
				...Array.from(list.children, (li) => {
					const div = document.createElement('div')
					div.append(...li.childNodes)
					return div
				}),
			)
	}
	const pics = [...root.querySelectorAll('img')]
	for (const [i, img] of pics.entries()) {
		await img.decode()
		if (img.src.startsWith('data:image/svg+xml') && img.naturalWidth < 4)
			throw Error('Check missing SVG glyph ' + uid)
		if (img.src.startsWith('data:image/svg+xml'))
			img.style.width = img.naturalWidth * 1.52 + 'px'
		else if (widths?.[i]) img.style.width = widths[i] * 1.18 + 'px'
		else if (img.naturalHeight < 40 && img.naturalWidth < 400)
			img.style.width = img.naturalWidth * 1.35 + 'px'
	}
	await document.fonts.ready
	if (root.scrollWidth > root.offsetWidth)
		root.style.width = root.scrollWidth + 14 + 'px'
	const bounds = root.getBoundingClientRect()
	const w = Math.ceil(Math.max(bounds.width, root.scrollWidth))
	const h = Math.ceil(Math.max(bounds.height, root.scrollHeight))
	if (
		(!root.textContent.trim() && !root.querySelector('img')) ||
		w > 2200 ||
		h < 30 ||
		h > 2400 ||
		/—→|←—/.test(root.textContent)
	)
		throw Error('Check layout ' + uid + ' ' + w + 'x' + h)
	return { width: w, height: h }
}

async function main(input, manifest, assets, output) {
	process.umask(0o077)
	assert(!existsSync(output), 'Choose a new private output file')
	const assetRoot = realpathSync(assets)
	const base = realpathSync(resolve(assetRoot, '..'))
	function svg(ref) {
		const path = realpathSync(resolve(assetRoot, ref))
		assert(path.startsWith(base + '/') && path.endsWith('.svg'))
		return 'data:image/svg+xml;base64,' + readFileSync(path, 'base64')
	}
	const data = JSON.parse(readFileSync(manifest, 'utf8'))
	const source = new Map(
		[...data.blocks, ...data.samples].map((e) => [e.id, e.items]),
	)
	const tmp = output + '.partial'
	copyFileSync(input, tmp, constants.COPYFILE_EXCL)
	const db = new DatabaseSync(tmp)
	const image = db.prepare('SELECT content FROM images WHERE id=?')
	const insert = db.prepare('INSERT OR IGNORE INTO images VALUES (?,?)')
	const update = db.prepare('UPDATE entries SET items=? WHERE id=?')
	const statements = db.prepare('SELECT id,slot,items FROM entries').all()
	const jobs = new Map()
	for (const entry of statements) {
		entry.items = JSON.parse(entry.items)
		entry.items.forEach((item, i) => {
			const raw = source.get(entry.id)?.[i]
			assert.equal(String(raw?.label), String(item.label))
			const { html, uid } = item
			assert.equal(
				raw.sig || '',
				item.sig,
				'Source signature mismatch for ' + entry.id,
			)
			assert(!item.picture, 'Start with the unmodified statement bank')
			const label = String(item.label)
			if (
				label === '32' &&
				/следующие превращения/.test(html) &&
				!/→|←|<img/.test(html)
			) {
				console.warn('Missing scheme, withholding from selection:', entry.id)
				assert.equal(
					entry.slot,
					32,
					'Cannot omit a question from a complete paper',
				)
				entry.incomplete = true
				return
			}
			if (!needsPicture(item, raw.html)) return
			const mathSource = raw.html.includes('<math') ? raw.html : null
			const refs = Array.from(
				raw.html.matchAll(/<img[^>]+src="([^"]+)"/g),
				(m) => m[1],
			)
			const widths = raw.widths
			const key = hash(JSON.stringify([label, html, mathSource, refs, widths]))
			if (!jobs.has(key))
				jobs.set(key, { uid, label, html, mathSource, refs, widths, items: [] })
			jobs.get(key).items.push(item)
		})
	}
	console.log('Pictures:', jobs.size)
	const browser = await chromium.launch({
		executablePath: process.env.CHROME_PATH,
	})
	try {
		const queue = jobs.values()
		let done = 0
		db.exec('BEGIN')
		async function render() {
			const page = await browser.newPage({
				viewport: { width: 1100, height: 950 },
				deviceScaleFactor: 1,
				offline: true,
			})
			await page.setContent(
				'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'"><style>' +
					css +
					'</style><main></main>',
			)
			const cdp = await page.context().newCDPSession(page)
			for (const {
				uid,
				label,
				html,
				mathSource,
				refs,
				widths,
				items,
			} of queue) {
				let index = 0
				const inline = html.replace(/asset:([0-9a-f]{64})/g, (_, k) => {
					const ref = refs[index++]
					return ref?.endsWith('.svg')
						? svg(ref)
						: 'data:image/png;base64,' +
								Buffer.from(image.get(k).content).toString('base64')
				})
				assert.equal(index, refs.length, uid)
				const size = await page.evaluate(layout, {
					uid,
					label,
					html: inline,
					mathSource,
					widths,
				})
				const { data } = await cdp.send('Page.captureScreenshot', {
					format: 'png',
					captureBeyondViewport: true,
					clip: { x: 0, y: 0, ...size, scale: 2 },
				})
				const bytes = Buffer.from(data, 'base64')
				assert.equal(bytes.readUInt32BE(16), size.width * 2)
				assert.equal(bytes.readUInt32BE(20), size.height * 2)
				const digest = hash(bytes)
				insert.run(digest, bytes)
				for (const item of items) item.picture = digest
				if (++done % 100 === 0) console.log('Rendered', done)
			}
		}
		await Promise.all(Array.from({ length: 4 }, render))
		for (const entry of statements) {
			if (entry.incomplete)
				db.prepare('DELETE FROM entries WHERE id=?').run(entry.id)
			else if (entry.items.some((i) => i.picture))
				update.run(JSON.stringify(entry.items), entry.id)
		}
		db.exec('COMMIT')
	} finally {
		await browser.close()
		db.close()
	}
	linkSync(tmp, output)
	unlinkSync(tmp)
}
main(...process.argv.slice(2)).catch((err) => {
	console.error(err)
	process.exitCode = 1
})
