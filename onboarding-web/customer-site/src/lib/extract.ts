import * as pdfjs from 'pdfjs-dist/legacy/build/pdf.mjs'
import 'pdfjs-dist/legacy/build/pdf.worker.mjs' // registers the PDF engine so it runs in the page itself
import { createWorker, type Worker } from 'tesseract.js'

let progress: (p: number) => void = () => {}
let worker: Promise<Worker> | null = null

// The OCR engine and English language data are fetched once from a CDN, then cached by the browser.
const ocr = () => (worker ??= createWorker('eng', 1, { logger: (m) => { if (m.status === 'recognizing text') progress(m.progress) } }))

async function pdfText(file: File): Promise<string> {
  const doc = await pdfjs.getDocument({ data: new Uint8Array(await file.arrayBuffer()) }).promise
  let out = ''
  for (let p = 1; p <= doc.numPages; p++) {
    const content = await (await doc.getPage(p)).getTextContent()
    const rows = new Map<number, string[]>()
    for (const it of content.items as { str: string; transform: number[] }[]) {
      const y = Math.round(it.transform[5] / 3)
      rows.set(y, [...(rows.get(y) ?? []), it.str])
    }
    out += [...rows.entries()].sort((a, b) => b[0] - a[0]).map((r) => r[1].join(' ')).join('\n') + '\n'
  }
  return out
}

// Phone photos can be huge; 2200px on the long edge is plenty for text and much faster.
function forOcr(file: File): Promise<Blob> {
  return new Promise((res, rej) => {
    const url = URL.createObjectURL(file); const img = new Image()
    img.onload = () => {
      const k = Math.min(1, 2200 / Math.max(img.width, img.height))
      const c = document.createElement('canvas'); c.width = Math.round(img.width * k); c.height = Math.round(img.height * k)
      const x = c.getContext('2d')!; x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); x.drawImage(img, 0, 0, c.width, c.height)
      URL.revokeObjectURL(url); c.toBlob((b) => (b ? res(b) : rej(new Error('encode'))), 'image/png')
    }
    img.onerror = () => { URL.revokeObjectURL(url); rej(new Error('bad image')) }
    img.src = url
  })
}

export async function readText(file: File, kind: 'pdf' | 'image', onProgress: (p: number) => void): Promise<string> {
  if (kind === 'pdf') {
    const t = await pdfText(file)
    if (t.trim().length > 20) return t
    // a PDF that is really a scan has no text layer: nothing to read here
    return ''
  }
  progress = onProgress
  const w = await ocr()
  const blob = await forOcr(file)
  const { data } = await w.recognize(blob)
  return data.text
}
