export const MAX_UPLOAD_BYTES = 50 * 1024 * 1024
const ACCEPTED_EXTENSIONS = ['.pdf', '.md']

/** Client-side mirror of the backend upload rules (type + 50 MB). */
export function validateUploadFile(file: File): string | null {
  const name = file.name.toLowerCase()
  if (!ACCEPTED_EXTENSIONS.some((extension) => name.endsWith(extension))) {
    return 'Format file harus PDF atau Markdown (.md).'
  }
  if (file.size === 0) return 'File kosong.'
  if (file.size > MAX_UPLOAD_BYTES) return 'Ukuran file maksimal 50 MB.'
  return null
}
