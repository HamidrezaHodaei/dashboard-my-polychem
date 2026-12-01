// File preview for every upload in the panel (PDF, JPG, JPEG, PNG) in one shared viewer -- no forced download.
//
//   viewOrDownload(name, () => apiFetchBlob(url))   <- what each store's downloadFile() calls
//
// A previewable file opens in <AppFilePreview> (mounted once in app.vue) with zoom (images), the browser's own
// page viewer (PDF) and a download button; anything else is downloaded as before. The bytes always come through the
// authenticated API endpoint of the module that owns the file, so the server's permission checks still decide
// who can see it -- the viewer adds no new way to reach a file.

const PREVIEWABLE = /\.(pdf|jpe?g|png)$/i

export interface PreviewState {
  open: boolean
  name: string
  kind: 'image' | 'pdf'
  url: string
  loading: boolean
  error: string
  blob: Blob | null
}

const state = reactive<PreviewState>({ open: false, name: '', kind: 'image', url: '', loading: false, error: '', blob: null })

export const isPreviewable = (name: string | null | undefined) => !!name && PREVIEWABLE.test(name)

export function downloadBlob(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function closePreview() {
  state.open = false
  if (state.url) URL.revokeObjectURL(state.url)
  state.url = ''
  state.blob = null
}

/** Open the viewer for a previewable file, or download any other file. */
export async function viewOrDownload(name: string, load: () => Promise<Blob>) {
  if (!isPreviewable(name)) { downloadBlob(name, await load()); return }
  closePreview()
  Object.assign(state, { open: true, name, kind: /\.pdf$/i.test(name) ? 'pdf' : 'image', loading: true, error: '' })
  try {
    const raw = await load()
    // the server may label the bytes generically: force the type the extension promises so the viewer renders them
    const type = /\.pdf$/i.test(name) ? 'application/pdf' : /\.png$/i.test(name) ? 'image/png' : 'image/jpeg'
    const blob = raw.type === type ? raw : new Blob([raw], { type })
    state.blob = blob
    state.url = URL.createObjectURL(blob)
  }
  catch (e) {
    state.error = e instanceof Error && e.message ? e.message : 'نمایش فایل انجام نشد.'
  }
  finally { state.loading = false }
}

export const usePreviewState = () => state
