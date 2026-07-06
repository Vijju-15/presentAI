'use client';
import { getSupabase } from './supabaseClient';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

async function authHeader() {
  const sb = getSupabase();
  const { data } = await sb.auth.getSession();
  const token = data?.session?.access_token;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function handle(res) {
  if (!res.ok) {
    let body = null;
    try {
      body = await res.json();
    } catch {}
    // `detail` may be a plain string (older handlers) or a structured object
    // like `{ message, reset_at, limit, used }` (e.g. the 429 daily-limit
    // response) — either way, reduce it to a sensible string for the message.
    const detail = body?.detail;
    const summary =
      (detail && typeof detail === 'object' ? detail.message : detail) ||
      body?.message ||
      (body ? JSON.stringify(body) : res.statusText);
    const err = new Error(`${res.status}: ${summary}`);
    err.status = res.status;
    err.body = body;
    throw err;
  }
  return res.json();
}

export async function apiGet(path) {
  const headers = await authHeader();
  const res = await fetch(`${API_URL}${path}`, { headers, cache: 'no-store' });
  return handle(res);
}

export async function apiPost(path, body) {
  const headers = { 'Content-Type': 'application/json', ...(await authHeader()) };
  const res = await fetch(`${API_URL}${path}`, {
    method: 'POST',
    headers,
    body: JSON.stringify(body ?? {}),
  });
  return handle(res);
}

export async function apiPatch(path, body) {
  const headers = { 'Content-Type': 'application/json', ...(await authHeader()) };
  const res = await fetch(`${API_URL}${path}`, {
    method: 'PATCH',
    headers,
    body: JSON.stringify(body ?? {}),
  });
  return handle(res);
}

export async function apiDelete(path) {
  const headers = await authHeader();
  const res = await fetch(`${API_URL}${path}`, { method: 'DELETE', headers });
  return handle(res);
}

export async function apiGetBlob(path) {
  const headers = await authHeader();
  const res = await fetch(`${API_URL}${path}`, { headers, cache: 'no-store' });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = j.detail || j.message || JSON.stringify(j);
    } catch {}
    throw new Error(`${res.status}: ${detail}`);
  }
  return res.blob();
}

export async function apiPostForm(path, formData) {
  const headers = await authHeader();
  const res = await fetch(`${API_URL}${path}`, {
    method: 'POST',
    headers,
    body: formData,
  });
  return handle(res);
}
