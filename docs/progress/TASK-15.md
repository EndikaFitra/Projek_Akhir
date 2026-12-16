# TASK-15 · Manajemen pengguna (admin)

**Status:** selesai · **Branch:** `feat/TASK-05-semantic` · **Tanggal:** 2026-12-03

## Ringkasan

| Komponen | Isi |
|---|---|
| `app/schemas/common.py` | `Page[T]` (`items`, `total`, `page`, `size`) — envelope paginasi sesuai API_SPEC |
| `app/schemas/admin_users.py` | `AdminUserCreate` (email lowercase, password ≥ 8, role default `user`), `AdminUserUpdate` (minimal satu field; selain itu 422), `AdminPasswordReset` |
| `app/repositories/users.py` | `list_users` (filter `q` pada email/nama via `ilike`, `role`, `is_active`, urut `created_at` desc dengan tie-break email, offset/limit), `delete` |
| `app/services/admin_users.py` | `create_user` (cek duplikat + tangkap `IntegrityError` → 409 `EMAIL_EXISTS`), `update_user` (tolak demote/nonaktifkan diri sendiri → 400 `CANNOT_MODIFY_SELF`; nonaktifkan user mencabut seluruh refresh token), `reset_password` (Argon2 baru + cabut refresh token), `delete_user` (tolak hapus diri sendiri) |
| `app/api/v1/admin_users.py` | Router `/admin/users` dengan dependency `require_role(ADMIN)`: `GET` (q/role/is_active/page/size), `POST` (201), `PATCH /{id}`, `POST /{id}/reset-password` (204), `DELETE /{id}` (204) |
| Test | `tests/integration/test_admin_users.py` (11 test) memakai database PostgreSQL hasil migrasi + token login nyata |

## Hasil verifikasi

- **Paginasi & filter:** 28 user seed → halaman default 20 item/total 28; `page=3&size=10` → 8 item; `q=user1` → 10; `role=admin` → 1; `is_active=false` → 2 (semua item nonaktif).
- **Validasi:** `page=0` dan `size=101` → 422; PATCH body kosong → 422.
- **RBAC:** tanpa token → 401; token user biasa → 403 `FORBIDDEN`; admin → 200.
- **CRUD:** create → 201 (email dinormalisasi lowercase, role tersimpan, password bisa dipakai login); email duplikat (beda kapitalisasi) → 409 `EMAIL_EXISTS`; update role/nama/aktif → 200; user tidak dikenal → 404.
- **Guard diri sendiri:** admin menurunkan role sendiri → 400, menonaktifkan diri sendiri → 400, menghapus diri sendiri → 400; mengganti nama sendiri → 200.
- **Efek samping keamanan:** menonaktifkan user dan reset password mencabut refresh token (refresh lama → 401, login lama → 401, password baru → 200).
- **Delete:** 204; delete ulang → 404; login user terhapus → 401.
- Quality gate: ruff + format lulus, mypy bersih (85 file), pytest **363 passed** (4 `slow` di-deselect).

## Keterbatasan

- `q` memakai `ILIKE '%...%'` tanpa index trigram; cukup untuk jumlah user kampus, optimasi bisa menyusul bila perlu.
- Belum ada endpoint `GET /admin/users/{id}` karena tidak ada di API_SPEC; detail diambil dari daftar.
- Email tidak dapat diubah setelah dibuat (sesuai API_SPEC; identitas login).
