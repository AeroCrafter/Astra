'use strict'
const $ = (id) => document.getElementById(id)
const icons = {
  archive: 'M3 4h18v5H3zM5 9v11h14V9M10 13h4',
  trash: 'M4 6h16M6 6l1 15h10l1-15M9 6V3h6v3M10 10v7m4-7v7',
  settings: 'M4 7h6m4 0h6M4 17h2m4 0h10M14 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M10 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  check: 'm5 12 4.5 4.5L19 7',
  history: 'M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l3 2',
  new: 'M13 5H6a3 3 0 0 0-3 3v10a3 3 0 0 0 3 3h10a3 3 0 0 0 3-3v-7M17 4l3 3m-1-5 3 3-10 10-4 1 1-4Z',
  plus: 'M12 4v16M4 12h16',
  up: 'M12 20V4M5 11l7-7 7 7',
  search: 'M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M16 16l5 5',
  folder: 'M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2ZM4 10h16',
  brain:
    'M12 6c0-2-1-3-3-3S6 4 6 6c-3 1-4 4-2 7-2 3 0 6 3 6 2 4 5 2 5-1ZM12 6c0-2 1-3 3-3s3 1 3 3c3 1 4 4 2 7 2 3 0 6-3 6-2 4-5 2-5-1M6 6l2 2M20 13l-3 1M9 14l-2 1M18 6l-2 2',
  panel: 'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2ZM9 4v16',
  chevron: 'M10 7l5 5-5 5',
  cpu: 'M6 5h12a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1M9 9h6v6H9ZM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
  film: 'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2M3 9h18M9 4 6 9m9-5-3 5m9-5-3 5',
  image:
    'M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2M3 17l5-5 4 4 4-6 5 6M10 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0',
  sound: 'M3 10v4M7.5 6v12M12 3v18M16.5 7v10M21 9v6',
  automatic: 'M9 4c1 6 2 7 8 8-6 1-7 2-8 8-1-6-2-7-8-8 6-1 7-2 8-8M19 2v6m-3-3h6M19 17v4m-2-2h4',
  close: 'M6 6l12 12M18 6 6 18',
  save: 'M12 3v12M6 9l6 6 6-6M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
  copy: 'M8 8h12v13H8ZM4 16H3V3h12v1',
  stop: 'M7 7h10v10H7Z',
}
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  for (const [k, v] of Object.entries({
    width: 19,
    height: 19,
    fill: 'none',
    stroke: 'currentColor',
    'stroke-width': 1.7,
    'stroke-linecap': 'round',
    'stroke-linejoin': 'round',
    viewBox: '0 0 24 24',
    'aria-hidden': 'true',
  }))
    svg.setAttribute(k, v)
  const p = document.createElementNS(svg.namespaceURI, 'path')
  p.setAttribute('d', icons[name])
  svg.append(p)
  return svg
}
document.querySelectorAll('[data-i]').forEach((el) => el.append(icon(el.dataset.i)))
function astraStar() {
  return document.querySelector('.identity svg').cloneNode(true)
}
$('brandMark').append(astraStar())
const systemDark = matchMedia('(prefers-color-scheme: dark)')
const themes = { system: 'System', light: 'Light', dark: 'Dark', glass: 'Liquid Glass' }
let writingTheme = false
function applyTheme(theme = 'system') {
  const root = document.documentElement
  const palette = theme === 'system' || theme === 'glass' ? (systemDark.matches ? 'dark' : 'light') : theme
  if (root.dataset.theme !== theme || root.dataset.palette !== palette) {
    root.dataset.theme = theme
    root.dataset.palette = palette
    window.webkit?.messageHandlers?.appearance?.postMessage(theme)
  }
  document
    .querySelectorAll('[data-choice]')
    .forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.choice === theme)))
}
systemDark.addEventListener('change', () => applyTheme(document.documentElement.dataset.theme))
applyTheme()
function settings() {
  const b = sheet('Settings', 'settings')
  const choices = el('div', 'appearances')
  choices.setAttribute('role', 'group')
  choices.setAttribute('aria-label', 'Appearance')
  for (const [key, label] of Object.entries(themes)) {
    const option = button('', async () => {
      if (writingTheme || key === home.theme) return
      writingTheme = true
      const before = home.theme
      applyTheme(key)
      try {
        const result = await api('/api/appearance', JSON.stringify({ theme: key }))
        home.theme = result.theme
      } catch (e) {
        applyTheme(before)
        throw e
      } finally {
        writingTheme = false
      }
    })
    option.dataset.choice = key
    const sample = el('span', 'themeSample')
    sample.setAttribute('aria-hidden', 'true')
    sample.append(el('i'), el('i'), astraStar())
    const caption = el('span', 'themeCaption', label)
    caption.append(icon('check'))
    option.append(sample, caption)
    choices.append(option)
  }
  b.append(
    el('h3', 'appearanceTitle', 'Appearance'),
    choices,
    el(
      'p',
      'muted preferenceNote',
      'System and Liquid Glass follow the light or dark appearance of this Mac.',
    ),
  )
  const links = el('div', 'settingsLinks')
  const archive = button('Archived chats', archivedChats, 'archive')
  archive.append(el('span', 'muted', String(home.archived || 0)), icon('chevron'))
  const files = button('Storage', () => storage(), 'folder')
  files.append(icon('chevron'))
  links.append(archive, files)
  b.append(links)
  applyTheme(home.theme)
}
const examples = {
  video:
    '做一条 15 秒高清竖屏舞蹈短片。原创 23 岁成年女舞者，酒红色露肩上衣和黑色长靴，夜景舞室，眼神和动作有感染力。给我原创配乐、成片和封面。',
  image: '做一张竖屏电影剧照，夜色里的海边公路，一辆银色跑车驶向远处灯塔，湿润的路面倒映蓝色暮光。不要文字。',
  audio: '请用自然的中文女声朗读：“灯光亮起，让每一步，都踩在自己的节拍上。”',
}
let home = null,
  thread = '',
  current = [],
  files = [],
  view = '',
  noticeTimer,
  openSheet = '',
  syncing = false,
  refreshing = false
const small = () => innerWidth <= 820
if (small()) $('shell').classList.add('closed')
const el = (tag, cls = '', text = '') => {
  const e = document.createElement(tag)
  e.className = cls
  e.textContent = text
  return e
}
const button = (text, handler, symbol = '') => {
  const b = el('button', '', text)
  b.type = 'button'
  if (symbol) b.prepend(icon(symbol))
  b.onclick = () => Promise.resolve(handler()).catch(fail)
  return b
}
const link = (text, url) => {
  const a = el('a', 'action', text)
  a.href = url
  a.download = ''
  a.prepend(icon('save'))
  return a
}
const row = (left, right) => {
  let r = el('div', 'row')
  r.append(
    typeof left === 'string' ? el('b', '', left) : left,
    typeof right === 'string' ? el('span', 'muted', right) : right,
  )
  return r
}
function notice(text) {
  $('notice').textContent = text
  $('notice').hidden = false
  clearTimeout(noticeTimer)
  noticeTimer = setTimeout(() => ($('notice').hidden = true), 5000)
}
function fail(error) {
  notice(error.message || String(error))
}
async function api(path, data) {
  const headers = { 'X-Astra': 'local' }
  if (typeof data === 'string') headers['Content-Type'] = 'application/json'
  const r = await fetch(path, {
    method: data ? 'POST' : 'GET',
    headers,
    body: data || undefined,
    cache: 'no-store',
  })
  if (!r.ok)
    throw Error(
      r.status === 401
        ? 'Open Astra from the Mac launcher to sign in.'
        : (await r.json().catch(() => ({}))).detail || 'Unable to reach the local service.',
    )
  return r.json()
}
function resize() {
  const box = $('prompt')
  box.style.height = '0'
  box.style.height = Math.max(44, box.scrollHeight) + 'px'
  $('submit').disabled = syncing || (!box.value.trim() && !files.length) || !home
  previewIntent()
}
function select(id = '', assetId = '') {
  if ($('prompt').value || files.length) drafts.set(thread, { text: $('prompt').value, files })
  else drafts.delete(thread)
  thread = id
  $('manage').hidden = !id
  view = 'loading'
  current = []
  delete $('dialog').dataset.origin
  files = drafts.get(id)?.files || []
  showAttachments()
  $('dialog').replaceChildren()
  $('prompt').value = drafts.get(id)?.text || ''
  resize()
  $('entry').classList.toggle('empty', !id)
  $('threadName').textContent = home?.threads.find((t) => t.id === id)?.title || 'New chat'
  if (small()) $('shell').classList.add('closed')
  sidebar()
  if (id) loadThread(true, assetId).catch(fail)
  else $('prompt').focus()
}
let sidebarRevision = ''
function sidebar() {
  if (!home) return
  const revision = JSON.stringify([thread, home.threads])
  if (revision !== sidebarRevision) {
    sidebarRevision = revision
    $('chats').replaceChildren(...home.threads.map(chatRow))
  }
  const ready = Object.values(home.models).every((m) => m.ready)
  $('asideStatus').textContent =
    home.ram + ' GB · ' + (ready && home.director ? 'Models ready' : 'Model setup')
  $('statusText').textContent = home.queue ? home.queue + ' active' : 'On this Mac'
  $('status').classList.toggle('busy', home.queue > 0)
}
async function refresh() {
  if (refreshing) return
  refreshing = true
  try {
    home = await api('/api/home')
    if (!writingTheme) applyTheme(home.theme)
    sidebar()
    if (thread) await loadThread(false)
    if (openSheet === 'computer' && $('sheet').open) computer(false)
  } finally {
    refreshing = false
  }
}
function markdown(node, text) {
  for (const part of text.split(/(```[\s\S]*?```)/)) {
    if (part.startsWith('```')) {
      const pre = el('pre')
      pre.append(el('code', '', part.slice(3, -3).replace(/^\w*\n/, '')))
      node.append(pre)
    } else
      for (const bit of part.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/)) {
        if (bit.startsWith('**') && bit.endsWith('**')) node.append(el('b', '', bit.slice(2, -2)))
        else if (bit.startsWith('`') && bit.endsWith('`')) node.append(el('code', '', bit.slice(1, -1)))
        else node.append(document.createTextNode(bit))
      }
  }
}
function joinControls(points, player) {
  const panel = el('div', 'joinReview')
  if (!points?.length) return panel
  const flagged = points.some((row) => row.flagged)
  panel.append(el('span', 'muted', flagged ? 'Possible jump' : 'Review joins'))
  for (const point of points) {
    const jump = button(formatTime(point.at), () => {
      player.currentTime = Math.max(0, point.at - 0.8)
      player.play().catch(fail)
    })
    if (point.flagged) jump.classList.add('suspicious')
    jump.title = point.flagged ? 'Review a possible abrupt change' : 'Play across this join'
    panel.append(jump)
  }
  return panel
}
function formatTime(seconds) {
  return Number(seconds.toFixed(1)) + 's'
}
function detailTime(detail) {
  const time = detail?.match(/([0-9]+(?:[.][0-9]+)?)s\b/)
  return time ? formatTime(Number(time[1])) : ''
}
function media(key, name) {
  const url = '/api/file/' + key + '/' + encodeURIComponent(name)
  const box = el('div', 'media'),
    ext = name.split('.').pop().toLowerCase()
  if (['png', 'jpg', 'jpeg', 'webp'].includes(ext)) {
    const image = el('img')
    image.src = url
    image.alt = name
    image.onclick = () => {
      if (image.requestFullscreen) image.requestFullscreen().catch(() => {})
      else image.webkitRequestFullscreen?.()
    }
    box.append(image)
  } else if (['mp4', 'mov', 'webm', 'm4v', 'wav', 'aac', 'flac', 'mp3', 'm4a'].includes(ext)) {
    const player = el(['mp4', 'mov', 'webm', 'm4v'].includes(ext) ? 'video' : 'audio')
    player.controls = true
    player.playsInline = true
    player.preload = 'metadata'
    player.src = url
    box.append(player)
  } else box.append(el('b', '', name))
  const tools = el('div', 'tools')
  tools.append(
    link('Save', url + '?download=true'),
    button(
      'Use again',
      () => {
        attach([{ name, ref: key + '/' + name }])
        $('prompt').focus()
      },
      'plus',
    ),
  )
  if (window.webkit?.messageHandlers?.shareAsset && !name.startsWith('Shot-'))
    tools.append(button('Share', () => window.webkit.messageHandlers.shareAsset.postMessage({ key, name })))
  box.append(tools)
  return box
}
async function act(j, op) {
  await api('/api/task/' + j.id + '/' + op, '{}')
  view = ''
  await refresh()
}
function turn(j) {
  const block = el('article', 'turn'),
    bubble = el('div', 'mine', j.prompt)
  if (j.attachments.length) {
    const items = el('div', 'sentFiles')
    for (const file of j.attachments) {
      const href = '/api/file/' + j.id + '/' + encodeURIComponent(file)
      if (/[.](png|jpe?g|webp|gif|bmp)$/i.test(file)) {
        const img = el('img')
        img.loading = 'lazy'
        img.src = href
        img.alt = file
        const view = button('', () => {
          const big = el('img', 'fullImage')
          big.src = href
          big.alt = file
          sheet('Attachment', 'attachment').append(big)
        })
        view.append(img)
        items.append(view)
      } else items.append(link(file, href + '?download=true'))
    }
    bubble.append(items)
  }
  const name = el('div', 'signature', 'Astra')
  name.prepend(astraStar())
  block.append(bubble, name)
  const busy = ['queued', 'running'].includes(j.state)
  const info = el('details'),
    s = el('summary', '', busy ? j.phase + (j.progress ? ' · ' + j.progress + '%' : '') : j.phase)
  info.append(s)
  for (const event of j.events) {
    const line = el('div', 'event', event.label)
    line.append(el('small', '', event.tool))
    info.append(line)
  }
  block.append(info)
  if (busy && j.plan.dance && j.plan.scenes?.length) {
    const progress = el('div', 'timeline')
    const title = el('div', 'row')
    const done = j.files.filter((f) => f.startsWith('Shot-')).length
    const total = j.plan.scenes.length
    title.append(
      el(
        'b',
        '',
        'Target ' + j.plan.seconds + 's · ' + j.plan.ratio + ' · ' + (j.plan.hd ? 'HD' : 'Standard'),
      ),
      el('span', 'muted', done + ' of ' + total + ' shots'),
    )
    progress.append(title)
    const meter = el('div', 'bars')
    for (let i = 0; i < total; i++)
      meter.append(el('i', i < done ? 'filled' : i === done ? 'processing' : ''))
    progress.append(meter)
    progress.append(
      el(
        'small',
        '',
        done
          ? 'These are individual previews. The full ' +
              j.plan.seconds +
              's video will appear here when ready.'
          : 'The cover and each shot will appear here as they finish.',
      ),
    )
    block.append(progress)
  }
  if (j.files.length) {
    const gallery = el('div', 'gallery')
    for (const f of j.files) {
      const asset = media(j.id, f)
      asset.dataset.filename = f
      if (f.endsWith('.mp4') && j.plan.action === 'video') {
        const still = [...j.files, ...j.attachments].find((n) => /\.(png|jpg|jpeg|webp)$/i.test(n))
        if (still) asset.querySelector('video').poster = '/api/file/' + j.id + '/' + encodeURIComponent(still)
      }
      const kind = f.endsWith('.mp4')
        ? 'Video'
        : f.endsWith('.png')
          ? j.files[0].endsWith('.mp4')
            ? 'Cover'
            : 'Image'
          : f.endsWith('.wav')
            ? 'Audio'
            : 'File'
      if (f.endsWith('.mp4')) {
        const preview = f.startsWith('Shot-')
        const player = asset.querySelector('video')
        const label = el('div', 'assetLabel ' + (preview ? 'draft' : 'final'))
        const sequence = parseInt(f.slice(5))
        const target = j.plan.seconds
        const count = j.plan.scenes?.length
        function videoLabel() {
          const actual = Number.isFinite(player.duration) ? formatTime(player.duration) : detailTime(j.reply)
          label.textContent = preview
            ? [
                'Preview ' + sequence + (count ? '/' + count : ''),
                actual,
                target ? 'Target ' + target + 's' : '',
              ]
                .filter(Boolean)
                .join(' · ')
            : ['Final video', actual].filter(Boolean).join(' · ')
        }
        player.addEventListener('loadedmetadata', videoLabel)
        videoLabel()
        asset.prepend(label)
        if (!preview && j.joins?.length) player.after(joinControls(j.joins, player))
      } else if (j.files.length > 1 || busy) asset.prepend(el('div', 'assetLabel', kind))
      gallery.append(asset)
    }
    block.append(gallery)
  }
  const response = el('div', j.state === 'error' ? 'answer failure' : j.files.length ? 'muted' : 'answer')
  markdown(response, j.preview || j.reply || '')
  block.append(response)
  const bar = el('div', 'tools')
  if (busy) bar.append(button('Stop', () => act(j, 'stop'), 'stop'))
  else {
    bar.append(
      button(
        'Edit prompt',
        () => {
          if ($('prompt').value.trim() || files.length)
            return notice('Send or clear the current draft first.')
          $('prompt').value = j.prompt
          attach(j.attachments.map((name) => ({ name, ref: j.id + '/' + name })))
          resize()
        },
        'new',
      ),
    )
    if (j.state !== 'done') bar.append(button('Retry', () => act(j, 'retry')))
    if (j.state === 'done' && !j.files.length) {
      bar.append(
        button(
          'Copy',
          async () => {
            await navigator.clipboard.writeText(j.reply)
            notice('Copied')
          },
          'copy',
        ),
      )
      bar.append(
        button(j.approved ? 'Remove from training' : 'Approve for training', () =>
          act(j, j.approved ? 'revoke' : 'approve'),
        ),
      )
    }
    if (j.files.length || j.state === 'error')
      bar.append(button('Show in Finder', () => act(j, 'reveal'), 'folder'))
  }
  block.append(bar)
  return block
}
async function loadThread(force, assetId) {
  const id = thread,
    arr = await api('/api/thread/' + thread)
  if (id !== thread) return
  const sig = arr
    .map((j) => [j.updated, j.state, j.phase, j.preview?.length, j.approved, j.progress].join('-'))
    .join('|')
  if (sig === view) return
  view = sig
  current = arr
  const pane = $('scroll'),
    pin = force || pane.scrollHeight - pane.scrollTop - pane.clientHeight < 150
  const root = $('dialog')
  const source = home.threads.find((t) => t.id === thread)?.origin
  if (source) root.dataset.origin = 'Continuing from ' + source + ' · Up to 8 recent messages included'
  else delete root.dataset.origin
  arr.forEach((j, i) => {
    const hash = [j.updated, j.state, j.phase, j.preview?.length, j.approved, j.progress].join('-')
    if (root.children[i]?.dataset.tag === hash) return
    const old = root.children[i]
    if (
      old &&
      j.state === 'running' &&
      old.dataset.files === JSON.stringify(j.files) &&
      j.files.length &&
      old.dataset.job === j.id
    ) {
      const summary = old.querySelector('summary')
      summary.textContent = j.phase + (j.progress ? ' · ' + j.progress + '%' : '')
      old.dataset.tag = hash
      return
    }
    const expanded = root.children[i]?.querySelector('details')?.open
    const node = turn(j)
    if (expanded) node.querySelector('details').open = true
    node.dataset.tag = hash
    node.dataset.job = j.id
    node.dataset.files = JSON.stringify(j.files)
    if (root.children[i]) root.children[i].replaceWith(node)
    else root.append(node)
  })
  if (pin && !root.querySelector('video:fullscreen'))
    requestAnimationFrame(() => {
      if (id !== thread) return
      const target =
        (assetId && Array.from(root.children).find((n) => n.dataset.job === assetId)) || root.lastElementChild
      const first = target?.querySelector('.timeline, .gallery')
      if (first) {
        const distance = first.getBoundingClientRect().top - pane.getBoundingClientRect().top
        pane.scrollTop = Math.max(0, pane.scrollTop + distance - 8)
      } else pane.scrollTop = pane.scrollHeight
    })
}
const drafts = new Map()
let previewTimer,
  previewIndex = 0
function previewIntent() {
  const target = $('intent')
  clearTimeout(previewTimer)
  const seq = ++previewIndex
  target.hidden = true
  if (!home || !$('prompt').value.trim()) return
  previewTimer = setTimeout(async () => {
    try {
      const r = await api(
        '/api/intent',
        JSON.stringify({ prompt: $('prompt').value, files: files.map((f) => f.name), thread }),
      )
      if (seq !== previewIndex) return
      target.textContent = r.summary
      target.hidden = !r.summary
    } catch {}
  }, 330)
}
function releaseFile(item) {
  if (item.preview?.startsWith('blob:')) URL.revokeObjectURL(item.preview)
  if (item.staged) api('/api/intake/' + item.staged + '/discard', '{}').catch(() => {})
}
function showAttachments() {
  $('attached').replaceChildren(
    ...files.map((item, i) => {
      const tag = el('div', 'tag')
      const ext = item.ext || '.' + item.name.split('.').pop().toLowerCase()
      if (/^[.](png|webp|jpe?g|gif|tiff?|bmp)$/i.test(ext)) {
        const image = el('img', 'thumb')
        item.preview ||= item.staged
          ? '/api/intake/' + item.staged
          : item.ref
            ? '/api/file/' + item.ref
            : URL.createObjectURL(item)
        image.src = item.preview
        image.alt = item.name
        const view = button('', () => {
          const body = sheet(item.name, 'attachment')
          const big = el('img', 'fullImage')
          big.src = item.preview
          big.alt = item.name
          body.append(big)
        })
        view.className = 'openThumb'
        view.title = 'Preview ' + item.name
        view.append(image)
        tag.append(view)
      } else tag.append(el('b', 'filetype', ext.slice(1).toUpperCase()))
      const copy = el('div', 'metadata')
      copy.append(el('span', '', item.name), el('small', '', item.size ? sizeText(item.size) : 'Library'))
      const close = button(
        '',
        () => {
          releaseFile(item)
          files.splice(i, 1)
          showAttachments()
          $('prompt').focus()
        },
        'close',
      )
      close.setAttribute('aria-label', 'Remove ' + item.name)
      close.className = 'removeFile'
      tag.append(copy, close)
      return tag
    }),
  )
  resize()
}
function attach(added) {
  const errors = []
  if ($('sheet').open) $('sheet').close()
  for (const item of added) {
    const ext = item.ext || '.' + item.name?.split('.').pop().toLowerCase()
    let err = item.error
    if (!err && home?.extensions && !home.extensions.includes(ext)) err = 'Unsupported file · ' + item.name
    if (!err && files.length >= 10) err = 'Attach up to 10 files.'
    if (!err && (item.size || 0) + files.reduce((n, f) => n + (f.size || 0), 0) > 1073741824)
      err = 'Keep attachments under 1 GB.'
    if (err) {
      errors.push(err)
      releaseFile(item)
    } else files.push(item)
  }
  if (errors.length) notice(errors.join(' · '))
  if (small()) $('shell').classList.add('closed')
  showAttachments()
  $('prompt').focus()
}
window.astraReceive = (items) => attach(items)
window.astraDrop = (on) => {
  $('dropZone').hidden = !on
}
function transferFiles(dt) {
  if (!dt) return []
  if (dt.files?.length) return Array.from(dt.files)
  return Array.from(dt.items || [])
    .filter((x) => x.kind === 'file')
    .map((x) => x.getAsFile())
    .filter(Boolean)
}
document.addEventListener(
  'paste',
  (e) => {
    const items = transferFiles(e.clipboardData)
    if (items.length) {
      e.preventDefault()
      attach(items)
      return
    }
    if (!$('sheet').open && !e.target.closest('textarea,input,[contenteditable=true]')) {
      const value = e.clipboardData?.getData('text/plain')
      if (value) {
        e.preventDefault()
        const box = $('prompt')
        box.focus()
        box.setRangeText(value, box.selectionStart, box.selectionEnd, 'end')
        resize()
      }
    }
  },
  true,
)
let dragDepth = 0
for (const kind of ['dragenter', 'dragover', 'dragleave', 'drop'])
  window.addEventListener(
    kind,
    (e) => {
      if (kind === 'dragleave') {
        if (--dragDepth <= 0) {
          dragDepth = 0
          window.astraDrop(false)
        }
        return
      }
      const data = e.dataTransfer
      if (kind === 'drop') {
        dragDepth = 0
        window.astraDrop(false)
        const incoming = transferFiles(data)
        if (incoming.length) {
          e.preventDefault()
          e.stopPropagation()
          attach(incoming)
        } else if (data?.types.includes('text/uri-list')) e.preventDefault()
        return
      }
      if (
        !Array.from(data?.types || []).some((t) =>
          ['Files', 'public.file-url', 'application/x-moz-file'].includes(t),
        )
      )
        return
      e.preventDefault()
      if (kind === 'dragenter') dragDepth++
      data.dropEffect = 'copy'
      window.astraDrop(true)
    },
    true,
  )
window.addEventListener('dragend', () => {
  dragDepth = 0
  window.astraDrop(false)
})
$('compose').onsubmit = async (e) => {
  e.preventDefault()
  const prompt = $('prompt').value.trim() || (files.length ? '请分析这些附件，概括内容和关键细节。' : '')
  if (!prompt || !home || syncing) return
  syncing = true
  $('submit').disabled = true
  try {
    if (await localCommand(prompt)) {
      $('prompt').value = ''
      return
    }
    const sentThread = thread,
      sentText = $('prompt').value,
      sentFiles = files.slice()
    const data = new FormData()
    data.append('prompt', prompt)
    data.append('thread', thread)
    for (const f of files)
      if (f.ref) data.append('assets', f.ref)
      else if (f.staged) data.append('staged', f.staged)
      else data.append('files', f)
    const job = await api('/api/send', data)
    for (const f of sentFiles) if (f.preview?.startsWith('blob:')) URL.revokeObjectURL(f.preview)
    const draft = thread === sentThread ? { text: $('prompt').value, files } : drafts.get(sentThread)
    if (draft) {
      draft.files = draft.files.filter((f) => !sentFiles.includes(f))
      if (draft.text === sentText) draft.text = ''
      drafts.set(sentThread, draft)
      if (thread === sentThread) {
        files = draft.files
        $('prompt').value = draft.text
        showAttachments()
      }
    }
    home = await api('/api/home')
    if (thread === sentThread) {
      if (!sentThread && draft) {
        drafts.set(job.thread, draft)
        files = []
        $('prompt').value = ''
      }
      select(job.thread)
    } else sidebar()
  } catch (err) {
    fail(err)
  } finally {
    syncing = false
    resize()
  }
}
$('prompt').oninput = resize
$('prompt').onkeydown = (e) => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229) {
    e.preventDefault()
    $('compose').requestSubmit()
  }
}
$('add').onchange = (e) => {
  attach([...e.target.files])
  e.target.value = ''
}
function sheet(title, key) {
  $('sheetBody').querySelector('video')?.pause()
  openSheet = key
  $('sheet').dataset.kind = key
  $('sheet').scrollTop = 0
  $('sheetTitle').textContent = title
  const b = $('sheetBody')
  b.replaceChildren()
  if (!$('sheet').open) $('sheet').showModal()
  return b
}
function computer(fresh = true) {
  const b = sheet('This Mac', 'computer')
  b.append(
    el('p', 'muted', 'Astra runs one model at a time and releases its memory before starting the next.'),
  )
  b.append(row('Qwen 3.6 · 27B', home.director ? 'Ready' : 'Not found'))
  if (home.choreographer) b.append(row('Dance director · LoRA', 'Active'))
  for (const [key, title] of Object.entries({
    image: 'Z-Image Turbo · 6-bit',
    tts: 'Qwen3 TTS · 8-bit',
    gemma: 'Gemma 3 · 12B',
    video: 'LTX 2.3 · 4-bit',
    music: 'ACE Music · Flash',
  })) {
    const m = home.models[key]
    if (!m) continue
    const pct = Math.min(100, (100 * m.loaded) / m.total)
    const a = el('div')
    a.append(
      el('b', '', title),
      el(
        'small',
        '',
        m.ready
          ? (m.total / 1e9).toFixed(1) + ' GB'
          : (m.loaded / 1e9).toFixed(1) + ' / ' + (m.total / 1e9).toFixed(1) + ' GB',
      ),
    )
    b.append(row(a, m.ready ? 'Ready' : Math.floor(pct) + '%'))
  }
  b.append(
    row('Unified memory', home.ram + ' GB'),
    row('Disk space available', home.free + ' GB'),
    el('p', 'muted', 'Conversations and generations stay on this Mac.'),
  )
  if (fresh) b.parentElement.scrollTop = 0
}
async function sourceSettings() {
  const b = sheet('Local histories', 'sources')
  const config = await api('/api/sources')
  if (openSheet !== 'sources') return
  b.append(
    el(
      'p',
      'muted',
      'Sync visible text from selected apps every three minutes. Turning a source off keeps its imported history.',
    ),
  )
  for (const name of config.available) {
    const label = el('label', 'row sourceChoice', name),
      box = el('input')
    box.type = 'checkbox'
    box.value = name
    box.checked = config.selected.includes(name)
    label.append(box)
    b.append(label)
  }
  const tools = el('div', 'tools')
  tools.append(
    button('Cancel', memory),
    button('Save sources', async () => {
      await api(
        '/api/sources',
        JSON.stringify({ clients: [...b.querySelectorAll('input:checked')].map((x) => x.value) }),
      )
      await refresh()
      await memory()
    }),
  )
  b.append(tools)
}
async function memory() {
  const b = sheet('Memory', 'memory'),
    m = home.memory
  b.append(el('p', '', m.messages.toLocaleString() + ' messages in ' + m.conversations + ' conversations.'))
  b.append(el('p', 'muted', 'Choose which local histories to sync or import a chat export here.'))
  const tools = el('div', 'tools')
  tools.append(
    button('Sync now', async () => {
      notice('Syncing…')
      await api('/api/sync', '{}')
      await refresh()
      await memory()
      notice('Sync complete')
    }),
    button('Import chats', () => $('import').click()),
    link('Export profile', '/api/export/profile'),
  )
  b.append(
    tools,
    el('h3', '', 'Other models'),
    el(
      'p',
      'muted',
      'Export a compact profile or connect a trusted local client. The read-only connector can search your conversations.',
    ),
    link('Local MCP configuration', '/api/export/connector'),
    el('h3', '', 'Sources'),
    button('Choose local histories', sourceSettings, 'history'),
  )
  for (const [name, n] of Object.entries(m.providers)) b.append(row(name, String(n)))
  if (home.sync.errors?.length)
    b.append(el('p', 'failure', home.sync.errors.length + ' sources need attention.'))
  b.append(
    el('h3', '', 'Training'),
    el('p', 'muted', 'Only replies you approve are included. No automatic training.'),
  )
  if (m.approved) b.append(link('Export ' + m.approved + ' approved pairs', '/api/export/approved'))
  else b.append(el('small', '', 'No approved replies yet.'))
  b.append(el('h3', '', 'Preferences'))
  const f = el('form', 'cluster'),
    note = el('input')
  note.placeholder = 'A preference to remember'
  note.maxLength = 400
  const add = el('button', 'solid', 'Save')
  f.append(note, add)
  f.onsubmit = async (e) => {
    e.preventDefault()
    try {
      await api('/api/remember', JSON.stringify({ note: note.value }))
      await refresh()
      await memory()
    } catch (error) {
      note.setCustomValidity(error.message)
      note.reportValidity()
    }
  }
  note.oninput = () => note.setCustomValidity('')
  b.append(f)
  const profile = await api('/api/memory')
  if (openSheet !== 'memory') return
  for (const p of profile.preferences) b.append(el('div', 'row', p))
  b.append(el('h3', '', 'Projects'))
  for (const p of profile.projects) {
    const a = el('div')
    a.append(el('b', '', p.name), el('small', '', p.summary))
    b.append(row(a, p.available ? 'On disk' : 'Offline'))
  }
}
$('import').onchange = async (e) => {
  try {
    const data = new FormData()
    data.append('file', e.target.files[0])
    const r = await api('/api/import', data)
    await refresh()
    await memory()
    $('sheetBody').prepend(el('p', '', r.count + ' conversations imported.'))
  } catch (error) {
    $('sheetBody').prepend(el('p', 'failure', error.message))
  } finally {
    e.target.value = ''
  }
}
async function continueChat() {
  const b = sheet('Continue a chat', 'continue')
  const q = el('input'),
    list = el('div')
  q.placeholder = 'Filter by title or app'
  b.append(
    el(
      'p',
      'muted',
      'Bring up to eight recent messages into a new local chat. Long messages are shortened. The original stays unchanged.',
    ),
    q,
    list,
  )
  async function entries() {
    const term = q.value
    const items = await api('/api/past?q=' + encodeURIComponent(term))
    if (q.value !== term) return
    list.replaceChildren()
    for (const item of items) {
      const card = el('div')
      card.append(
        el('small', '', item.source + ' · ' + item.time.slice(0, 10)),
        el('div', 'pastTitle', item.title),
      )
      list.append(
        row(
          card,
          button('Continue', async () => {
            const r = await api('/api/continue/' + item.id, '{}')
            home = await api('/api/home')
            $('sheet').close()
            select(r.thread)
            $('prompt').focus()
          }),
        ),
      )
    }
    if (!items.length) list.append(el('p', 'muted', 'No matching conversations.'))
  }
  q.focus()
  q.oninput = () => entries().catch(fail)
  await entries()
}
function search() {
  const b = sheet('Search memory', 'search'),
    q = el('input'),
    out = el('div')
  q.placeholder = 'Find a project, question or phrase'
  q.setAttribute('aria-label', 'Search memory')
  q.autocomplete = 'off'
  const field = el('div', 'searchField')
  field.append(icon('search'), q)
  b.append(field, out)
  q.focus()
  let timer
  q.oninput = () => {
    clearTimeout(timer)
    timer = setTimeout(async () => {
      const term = q.value.trim(),
        found = await api('/api/search?q=' + encodeURIComponent(term))
      if (term !== q.value.trim()) return
      out.replaceChildren()
      if (!found.length && term) out.append(el('p', 'muted', 'No matches. Try a shorter phrase.'))
      for (const h of found) {
        const item = el('div', 'snippet')
        item.append(
          el('small', '', h.kind),
          el('b', '', h.title),
          el('div', '', h.text),
          button('Add to message', () => {
            $('prompt').value += '\n' + h.text
            $('sheet').close()
            resize()
            $('prompt').focus()
          }),
        )
        out.append(item)
      }
    }, 240)
  }
}
async function library() {
  const b = sheet('Library', 'library')
  const data = await api('/api/library')
  if (openSheet !== 'library') return
  if (!data.length) b.append(el('p', 'muted', 'Generated files will appear here.'))
  for (const item of data) {
    const line = el('div')
    const duration = detailTime(item.detail)
    const version = item.native ? ' · Native 24 fps' : item.continuous ? ' · Continuous motion' : ''
    line.append(
      el('b', '', duration ? 'Final video · ' + duration + version : item.name),
      el('small', '', item.title.slice(0, 30)),
    )
    const tools = el('div', 'tools')
    if (item.name.endsWith('.mp4')) tools.append(button('Play', () => playLocal(item), 'film'))
    tools.append(
      link('Save', '/api/file/' + item.key + '/' + item.name + '?download=true'),
      button('View', () => {
        $('sheet').close()
        select(item.thread, item.key)
      }),
    )
    b.append(row(line, tools))
  }
}
function chatRow(t) {
  const wrap = el('div', 'chatRow')
  wrap.dataset.chat = t.id
  const text = button(t.title, () => select(t.id))
  text.title = t.title
  text.classList.toggle('working', ['running', 'queued'].includes(t.state))
  wrap.classList.toggle('selected', thread === t.id)
  const more = button('•••', () => chatMenu(t, more))
  more.className = 'chatMore'
  more.title = 'Chat options'
  more.setAttribute('aria-label', 'Options for ' + t.title)
  more.setAttribute('aria-haspopup', 'true')
  wrap.oncontextmenu = (e) => {
    e.preventDefault()
    chatMenu(t, more)
  }
  wrap.append(text, more)
  return wrap
}
function chatMenu(t, anchor) {
  const menu = el('div', 'chatMenu')
  menu.popover = 'auto'
  const action = (label, handler, symbol) =>
    button(
      label,
      () => {
        menu.hidePopover()
        return handler()
      },
      symbol,
    )
  const del = action('Delete', () => confirmDelete(t), 'trash')
  del.className = 'danger'
  menu.append(
    action('Archive', () => archiveChat(t), 'archive'),
    action('Manage files', () => storage(t), 'folder'),
    del,
  )
  document.body.append(menu)
  menu.addEventListener('toggle', (e) => {
    if (e.newState === 'closed') {
      menu.remove()
      anchor.setAttribute('aria-expanded', 'false')
    }
  })
  menu.showPopover()
  anchor.setAttribute('aria-expanded', 'true')
  const r = anchor.getBoundingClientRect()
  menu.style.left =
    Math.max(10, Math.min(innerWidth - menu.offsetWidth - 10, r.right - menu.offsetWidth)) + 'px'
  menu.style.top =
    (r.bottom + menu.offsetHeight < innerHeight - 10 ? r.bottom + 2 : r.top - menu.offsetHeight - 2) + 'px'
  menu.firstElementChild.focus({ preventScroll: true })
  menu.onkeydown = (e) => {
    if (!['ArrowDown', 'ArrowUp'].includes(e.key)) return
    e.preventDefault()
    const list = [...menu.children]
    list[
      (list.indexOf(document.activeElement) + (e.key === 'ArrowDown' ? 1 : -1) + list.length) % list.length
    ].focus()
  }
}
async function archiveChat(t, restore = false) {
  await api('/api/thread/' + t.id + (restore ? '/restore' : '/archive'), '{}')
  home = await api('/api/home')
  $('sheet').close()
  if (thread === t.id && !restore && !$('prompt').value && !files.length) select()
  else sidebar()
  notice(restore ? 'Chat restored.' : 'Chat archived. Find it in Settings → Archived chats.')
}
async function archivedChats() {
  const b = sheet('Archived chats', 'archived')
  const items = await api('/api/archived')
  if (openSheet !== 'archived') return
  b.append(button('‹ Settings', settings))
  if (!items.length) b.append(el('p', 'muted', 'No archived chats.'))
  for (const t of items) {
    const tools = el('div', 'tools')
    const remove = button('Delete', () => confirmDelete(t))
    remove.className = 'danger'
    tools.append(
      button('Restore', () => archiveChat(t, true)),
      remove,
    )
    const title = button(t.title, () => {
      $('sheet').close()
      select(t.id)
      $('threadName').textContent = t.title
    })
    title.className = 'archiveName'
    b.append(row(title, tools))
  }
}
function confirmDelete(t) {
  const b = sheet('Delete chat?', 'delete')
  b.append(
    el('p', 'pastTitle', t.title),
    el(
      'p',
      'muted',
      'This deletes the conversation, search entries and approved training pairs from Astra. Files go to Recovery. Original chats in other apps are unchanged.',
    ),
  )
  const bar = el('div', 'tools confirm')
  const del = button('Delete chat', async () => {
    del.disabled = true
    try {
      await api('/api/hide/' + t.id, '{}')
      home = await api('/api/home')
      $('sheet').close()
      if (thread === t.id) select()
      else sidebar()
      notice('Chat deleted. Files are in Settings → Storage → Recovery.')
    } catch (e) {
      del.disabled = false
      b.append(el('p', 'failure', e.message))
    }
  })
  del.className = 'danger'
  bar.append(
    button('Cancel', () => $('sheet').close()),
    del,
  )
  b.append(bar)
  bar.firstElementChild.focus()
}
function sizeText(n) {
  if (n < 1024) return n + ' B'
  if (n < 1048576) return (n / 1024).toFixed(1) + ' KB'
  if (n < 1073741824) return (n / 1048576).toFixed(1) + ' MB'
  return (n / 1073741824).toFixed(2) + ' GB'
}
async function storage(t = null, message = '') {
  const b = sheet(t ? 'Chat storage' : 'Storage', 'storage')
  const suffix = t ? '?thread=' + t.id : ''
  const info = await api('/api/storage' + suffix)
  if (openSheet !== 'storage') return
  if (!t) b.append(button('‹ Settings', settings))
  else b.append(el('p', 'pastTitle', t.title))
  if (message) b.append(el('p', 'clearNote', message))
  b.append(row('Saved files & protected data', sizeText(info.files)))
  for (const [category, title] of [
    ['cache', 'Render cache'],
    ['logs', 'Task logs'],
  ]) {
    const left = el('div')
    left.append(el('b', '', title), el('small', '', sizeText(info[category])))
    const clear = button('Clear…', () => {
      const body = sheet('Clear ' + title.toLowerCase() + '?', 'confirmClear')
      body.append(
        el('p', '', sizeText(info[category]) + (t ? ' in this chat' : ' in completed chats')),
        el(
          'p',
          'muted',
          category === 'cache'
            ? 'Remove temporary shots and intermediate files. Final videos, images, audio, uploads, chats and models stay on this Mac.'
            : 'Remove diagnostic logs and intermediate text output for completed tasks. This cannot be undone. Chats and media will stay.',
        ),
      )
      const bar = el('div', 'tools confirm')
      const go = button('Clear ' + title.toLowerCase(), async () => {
        go.disabled = true
        try {
          const result = await api('/api/storage/' + category + suffix, '{}')
          await storage(
            t,
            'Cleared ' +
              sizeText(result.cleared) +
              (result.skipped ? ' · ' + result.skipped + ' files skipped' : ''),
          )
        } catch (e) {
          go.disabled = false
          body.append(el('p', 'failure', e.message))
        }
      })
      go.className = 'danger'
      bar.append(
        button('Cancel', () => storage(t)),
        go,
      )
      body.append(bar)
      bar.firstElementChild.focus()
    })
    clear.disabled = !info[category]
    b.append(row(left, clear))
  }
  b.append(
    el('p', 'muted', 'Cleanup skips unfinished jobs, saved media, uploads, models and personal memory.'),
  )
  const bridge = window.webkit?.messageHandlers?.recovery
  if (!t) {
    b.append(el('h3', '', 'Recovery'), row('Files from deleted chats', sizeText(info.removed)))
    if (bridge && info.removed) {
      const tools = el('div', 'tools')
      tools.append(
        button('Show in Finder', () => bridge.postMessage('open'), 'folder'),
        button('Move to Trash…', () => bridge.postMessage('trash'), 'trash'),
      )
      b.append(tools)
    }
  }
}
window.recoveryUpdated = () => {
  if (openSheet === 'storage') storage().catch(fail)
}
function playLocal(item) {
  const b = sheet('Final video · ' + detailTime(item.detail), 'player')
  const player = el('video', 'cinema')
  player.controls = true
  player.playsInline = true
  player.src = '/api/file/' + item.key + '/' + encodeURIComponent(item.name)
  const actions = el('div', 'tools')
  actions.append(
    button('Library', library, 'folder'),
    button('View chat', () => {
      $('sheet').close()
      select(item.thread, item.key)
    }),
    link('Save', player.src + '?download=true'),
  )
  b.append(player, joinControls(item.joins, player), actions)
  player.play().catch(() => {})
}
async function localCommand(prompt) {
  if (files.length) return false
  const q = prompt.trim().replace(/[。！.!]$/, '')
  if (
    /^(?:打开|查看|管理)?(?:缓存管理|存储管理|储存空间|清理缓存|清除缓存|管理缓存|清空缓存|storage)$/i.test(q)
  ) {
    await storage()
    return true
  }
  if (/^(?:打开|查看|管理)?(?:已归档的?对话|归档列表|归档的对话|archived chats)$/i.test(q)) {
    await archivedChats()
    return true
  }
  if (/^(?:打开|查看)?(?:外观设置|主题设置|设置|settings)$/i.test(q)) {
    settings()
    return true
  }
  if (
    !/^(?:请|帮我|给我|我想|再|直接|在这里|在应用里|在本地)*(?:放一下|播放|打开|看一下|看看|调出|找出|看|play\b|show\b)/i.test(
      q,
    ) ||
    !/视频|成片|完整版|秒|\d+s\b|film|video/i.test(q) ||
    /重新生成|合成|制作|做个|怎么|为什么|分析|导出|剪辑|下载|修改/.test(q)
  )
    return false
  const normalized = q
    .replaceAll(/三十多|三十二/g, '32')
    .replaceAll('三十', '30')
    .replaceAll('十五', '15')
    .replaceAll('半分钟', '30秒')
  const duration = Number(normalized.match(/(\d+)\s*(?:秒|s\b)/i)?.[1])
  let items = (await api('/api/library')).filter((it) => it.name.endsWith('.mp4'))
  const secs = (it) => parseFloat(detailTime(it.detail))
  if (duration) {
    const exact = items.filter((it) => Math.abs(secs(it) - duration) < 0.1)
    items = exact.length
      ? exact
      : duration === 30
        ? items.filter((it) => secs(it) >= 30 && secs(it) < 40)
        : []
  }
  if (/完整版|完整的|最长/.test(q)) items.sort((a, b) => secs(b) - secs(a))
  const item = /新版|最新|刚做|连贯|连续|latest|newest/i.test(q)
    ? items[0]
    : items.find((it) => it.thread === thread) || items[0]
  if (item) playLocal(item)
  else await library()
  return true
}

function manage() {
  const t = home.threads.find((t) => t.id === thread)
  const b = sheet('Chat options', 'manage')
  if (current.length)
    b.append(
      link('Save profile and this conversation', '/api/portable/' + thread),
      el(
        'p',
        'muted',
        'The export includes personal preferences, project summaries and this chat. Review before sharing.',
      ),
    )
  const bar = el('div', 'tools')
  if (t)
    bar.append(
      button('Archive', () => archiveChat(t), 'archive'),
      button('Manage files', () => storage(t), 'folder'),
    )
  else bar.append(button('Restore', () => archiveChat({ id: thread }, true), 'archive'))
  const del = button(
    'Delete…',
    () => confirmDelete(t || { id: thread, title: $('threadName').textContent }),
    'trash',
  )
  del.className = 'danger'
  bar.append(del)
  b.append(bar)
}
const actions = {
  settings,
  manage,
  continue: continueChat,
  new: () => select(),
  panel: () => $('shell').classList.toggle('closed'),
  close: () => $('sheet').close(),
  attach: () => $('add').click(),
  search,
  memory,
  library,
  computer,
}
document.querySelectorAll('[data-act]').forEach(
  (b) =>
    (b.onclick = () => {
      if (home || b.dataset.act === 'close') Promise.resolve(actions[b.dataset.act]()).catch(fail)
    }),
)
document.querySelectorAll('[data-example]').forEach(
  (b) =>
    (b.onclick = () => {
      $('prompt').value = examples[b.dataset.example]
      resize()
      $('prompt').focus()
    }),
)
$('sheet').onclose = () => {
  $('sheetBody').querySelector('video')?.pause()
  openSheet = ''
}
$('sheet').onclick = (e) => {
  if (e.target === $('sheet')) {
    const b = e.target.getBoundingClientRect()
    if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom)
      e.target.close()
  }
}
document.querySelector('main').addEventListener('pointerdown', (e) => {
  if (small() && !$('shell').classList.contains('closed') && !e.target.closest('[data-act="panel"]'))
    $('shell').classList.add('closed')
})
document.onkeydown = (e) => {
  if (e.metaKey && e.key === ',' && home) {
    e.preventDefault()
    settings()
  } else if (e.metaKey && e.key === 'k' && home) {
    e.preventDefault()
    search()
  }
}
async function init() {
  const key = location.hash.slice(1)
  history.replaceState({}, '', '/')
  if (key) await api('/session', JSON.stringify({ key }))
  await refresh()
  if (home.extensions) $('add').accept = home.extensions.join(',')
  resize()
  if (!small()) $('prompt').focus()
  let counter = 0
  setInterval(() => {
    if (home?.queue || ++counter % 8 === 0 || openSheet === 'computer') refresh().catch(fail)
  }, 1300)
}
init().catch((e) => {
  fail(e)
  $('statusText').textContent = 'Open the Mac launcher'
  $('asideStatus').textContent = 'Disconnected'
})
