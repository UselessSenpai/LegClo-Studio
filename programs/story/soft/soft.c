/* Drawing by the processor alone: the same picture as raster_gl.Compositor (OpenGL), for computers without a usable graphics card.
   The orders of one picture are collected and then carried out in strips of BAND rows, shared between all processor cores: everything a strip
   needs stays in the processor's cache. Figures are drawn with 2 x 2 samples per picture point like on the graphics card.
   Numbers: 16 bit whole numbers, ONE (= 255 * 64) stands for 1.0, order R G B A, premultiplied; values up to 2.0 fit (light effects).
   Built for SSSE3 (every x64 processor since 2006), AVX2 and ARM (NEON) by build.py. */
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#if defined(_WIN32)
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#define API __declspec(dllexport)
typedef CRITICAL_SECTION Mutex; typedef CONDITION_VARIABLE Cond;
#define m_init(m) InitializeCriticalSection(m)
#define m_lock(m) EnterCriticalSection(m)
#define m_unlock(m) LeaveCriticalSection(m)
#define c_init(c) InitializeConditionVariable(c)
#define c_wait(c, m) SleepConditionVariableCS(c, m, INFINITE)
#define c_all(c) WakeAllConditionVariable(c)
#else
#include <pthread.h>
#define API __attribute__((visibility("default")))
typedef pthread_mutex_t Mutex; typedef pthread_cond_t Cond;
#define m_init(m) pthread_mutex_init(m, 0)
#define m_lock(m) pthread_mutex_lock(m)
#define m_unlock(m) pthread_mutex_unlock(m)
#define c_init(c) pthread_cond_init(c, 0)
#define c_wait(c, m) pthread_cond_wait(c, m)
#define c_all(c) pthread_cond_broadcast(c)
#endif
#define INL static inline __attribute__((always_inline))
#define ONE 16320
#if defined(__aarch64__) || defined(_M_ARM64)
#define BAND 4      /* a strip has to fit into the second level cache; small cores have 256 KB or less */
#else
#define BAND 8
#endif

/* ---- vectors: NP = picture points (4 x 16 bit) per vector ---- */
#if defined(__AVX2__)
#include <immintrin.h>
#define NP 4
typedef __m256i V;
INL V ld(const void *p) { return _mm256_loadu_si256((const V *)p); }
INL void st(void *p, V a) { _mm256_storeu_si256((V *)p, a); }
INL V add(V a, V b) { return _mm256_adds_epi16(a, b); }
INL V sub(V a, V b) { return _mm256_sub_epi16(a, b); }
INL V mul(V a, V b) { return _mm256_mulhrs_epi16(a, b); }      /* a * b / 32768, rounded */
INL V vmin(V a, V b) { return _mm256_min_epi16(a, b); }
INL V vmax(V a, V b) { return _mm256_max_epi16(a, b); }
INL V avg(V a, V b) { return _mm256_avg_epu16(a, b); }
INL V shl(V a, int n) { return _mm256_slli_epi16(a, n); }
INL V shr(V a, int n) { return _mm256_srai_epi16(a, n); }
INL V set(int x) { return _mm256_set1_epi16((short)x); }
INL V set4(int r, int g, int b, int a) { return _mm256_setr_epi16(r, g, b, a, r, g, b, a, r, g, b, a, r, g, b, a); }
#define channel(a, k) _mm256_shufflehi_epi16(_mm256_shufflelo_epi16(a, (k) * 0x55), (k) * 0x55)      /* one colour of every point four times */
INL V alpha(V a) { return _mm256_shuffle_epi8(a, _mm256_setr_epi8(6, 7, 6, 7, 6, 7, 6, 7, 14, 15, 14, 15, 14, 15, 14, 15, 6, 7, 6, 7, 6, 7, 6, 7, 14, 15, 14, 15, 14, 15, 14, 15)); }
INL V and_(V a, V b) { return _mm256_and_si256(a, b); }
INL V andnot(V a, V b) { return _mm256_andnot_si256(a, b); }
INL V sel(V m, V a, V b) { return _mm256_blendv_epi8(b, a, m); }
INL int zero(V a) { return _mm256_testz_si256(a, a); }
INL int full(V a) { return _mm256_movemask_epi8(_mm256_cmpeq_epi16(a, _mm256_set1_epi16(ONE))) == -1; }
INL V from8(const uint8_t *p) { return _mm256_slli_epi16(_mm256_cvtepu8_epi16(_mm_loadu_si128((const __m128i *)p)), 6); }
INL V sum2(V a, V b) { V l = _mm256_unpacklo_epi64(a, b), h = _mm256_unpackhi_epi64(a, b); return _mm256_permute4x64_epi64(_mm256_avg_epu16(l, h), 0xD8); }      /* means of neighbouring points */
#define NP8 8
INL void to8(uint8_t *d, const int16_t *s, int bgr) {      /* 8 points */
  V r = _mm256_set1_epi16(32), a = _mm256_srai_epi16(_mm256_adds_epi16(ld(s), r), 6), b = _mm256_srai_epi16(_mm256_adds_epi16(ld(s + 16), r), 6);
  V p = _mm256_permute4x64_epi64(_mm256_packus_epi16(a, b), 0xD8);
  if (bgr) p = _mm256_shuffle_epi8(p, _mm256_setr_epi8(2, 1, 0, 3, 6, 5, 4, 7, 10, 9, 8, 11, 14, 13, 12, 15, 2, 1, 0, 3, 6, 5, 4, 7, 10, 9, 8, 11, 14, 13, 12, 15));
  st(d, _mm256_or_si256(p, _mm256_set1_epi32((int)0xFF000000))); }
typedef __m128i Pos;      /* positions of NP samples, 16.16 fixed point */
INL Pos pos(int32_t a, int32_t d) { return _mm_add_epi32(_mm_set1_epi32(a), _mm_mullo_epi32(_mm_set1_epi32(d), _mm_setr_epi32(0, 1, 2, 3))); }
INL Pos posn(const int32_t *p) { return _mm_loadu_si128((const __m128i *)p); }
INL Pos next(Pos a, int32_t d) { return _mm_add_epi32(a, _mm_set1_epi32(d * 4)); }
INL Pos at(int32_t a, Pos steps) { return _mm_add_epi32(_mm_set1_epi32(a), steps); }
INL Pos within(Pos a, int32_t m) { return _mm_min_epi32(_mm_max_epi32(a, _mm_setzero_si128()), _mm_set1_epi32(m)); }
INL V fetch(const uint8_t *t, int pitch, Pos uu, Pos vv) {
  int32_t o[4];
  _mm_storeu_si128((__m128i *)o, _mm_add_epi32(_mm_mullo_epi32(_mm_srai_epi32(vv, 16), _mm_set1_epi32(pitch)), _mm_slli_epi32(_mm_srai_epi32(uu, 16), 2)));
  const uint8_t *a = t + o[0], *b = t + o[1], *c = t + o[2], *d = t + o[3];
#define Q(x) (*(const long long *)(x))
  /* two neighbouring points per sample as bytes R R' G G' ...; weights 1/128 as unsigned bytes, colours shifted to -128..127 -> one multiplication does the whole horizontal step */
  const V il = _mm256_setr_epi8(0, 4, 1, 5, 2, 6, 3, 7, 8, 12, 9, 13, 10, 14, 11, 15, 0, 4, 1, 5, 2, 6, 3, 7, 8, 12, 9, 13, 10, 14, 11, 15), bias = _mm256_set1_epi8((char)0x80);
  V T = _mm256_inserti128_si256(_mm256_castsi128_si256(_mm_set_epi64x(Q(b), Q(a))), _mm_set_epi64x(Q(d), Q(c)), 1), B = _mm256_inserti128_si256(_mm256_castsi128_si256(_mm_set_epi64x(Q(b + pitch), Q(a + pitch))), _mm_set_epi64x(Q(d + pitch), Q(c + pitch)), 1);
#undef Q
  T = _mm256_xor_si256(_mm256_shuffle_epi8(T, il), bias); B = _mm256_xor_si256(_mm256_shuffle_epi8(B, il), bias);
  const V sp = _mm256_setr_epi8(0, 1, 0, 1, 0, 1, 0, 1, 8, 9, 8, 9, 8, 9, 8, 9, 0, 1, 0, 1, 0, 1, 0, 1, 8, 9, 8, 9, 8, 9, 8, 9);
  __m128i f7 = _mm_and_si128(_mm_srli_epi32(uu, 9), _mm_set1_epi32(127)); f7 = _mm_add_epi32(_mm_sub_epi32(_mm_slli_epi32(f7, 8), f7), _mm_set1_epi32(128));      /* fx * 256 + (128 - fx) */
  V wx = _mm256_shuffle_epi8(_mm256_cvtepu32_epi64(f7), sp), wy = _mm256_shuffle_epi8(_mm256_cvtepu32_epi64(_mm_srli_epi32(_mm_and_si128(vv, _mm_set1_epi32(0xFF00)), 1)), sp);
  T = _mm256_maddubs_epi16(wx, T); B = _mm256_maddubs_epi16(wx, B);
  return _mm256_add_epi16(_mm256_srai_epi16(_mm256_add_epi16(T, mul(_mm256_sub_epi16(B, T), wy)), 1), _mm256_set1_epi16(8192)); }
/* the same for samples close together (figures are drawn enlarged in the 2 x 2 grid): one 16 byte load per texture row; near = steps small enough, otherwise fetch() */
INL V fetch_near(const uint8_t *t, int pitch, Pos uu, Pos vv) {
  __m128i iu = _mm_srai_epi32(uu, 16), iv = _mm_srai_epi32(vv, 16);
  if (_mm_movemask_epi8(_mm_cmpeq_epi32(iv, _mm_shuffle_epi32(iv, 0))) != 0xFFFF) return fetch(t, pitch, uu, vv);
  int a = _mm_cvtsi128_si32(iu), b = _mm_extract_epi32(iu, 3); if (b < a) a = b;
  const uint8_t *p = t + (ptrdiff_t)_mm_cvtsi128_si32(iv) * pitch + (ptrdiff_t)a * 4;
  const V rep = _mm256_setr_epi8(0, 0, 0, 0, 0, 0, 0, 0, 8, 8, 8, 8, 8, 8, 8, 8, 0, 0, 0, 0, 0, 0, 0, 0, 8, 8, 8, 8, 8, 8, 8, 8), il = _mm256_setr_epi8(0, 4, 1, 5, 2, 6, 3, 7, 0, 4, 1, 5, 2, 6, 3, 7, 0, 4, 1, 5, 2, 6, 3, 7, 0, 4, 1, 5, 2, 6, 3, 7);
  V ctl = _mm256_add_epi8(_mm256_shuffle_epi8(_mm256_cvtepu32_epi64(_mm_slli_epi32(_mm_sub_epi32(iu, _mm_set1_epi32(a)), 2)), rep), il);
  const V bias = _mm256_set1_epi8((char)0x80), sp = _mm256_setr_epi8(0, 1, 0, 1, 0, 1, 0, 1, 8, 9, 8, 9, 8, 9, 8, 9, 0, 1, 0, 1, 0, 1, 0, 1, 8, 9, 8, 9, 8, 9, 8, 9);
  V T = _mm256_xor_si256(_mm256_shuffle_epi8(_mm256_broadcastsi128_si256(_mm_loadu_si128((const __m128i *)p)), ctl), bias), B = _mm256_xor_si256(_mm256_shuffle_epi8(_mm256_broadcastsi128_si256(_mm_loadu_si128((const __m128i *)(p + pitch))), ctl), bias);
  __m128i f7 = _mm_and_si128(_mm_srli_epi32(uu, 9), _mm_set1_epi32(127)); f7 = _mm_add_epi32(_mm_sub_epi32(_mm_slli_epi32(f7, 8), f7), _mm_set1_epi32(128));
  V wx = _mm256_shuffle_epi8(_mm256_cvtepu32_epi64(f7), sp), wy = _mm256_shuffle_epi8(_mm256_cvtepu32_epi64(_mm_srli_epi32(_mm_and_si128(vv, _mm_set1_epi32(0xFF00)), 1)), sp);
  T = _mm256_maddubs_epi16(wx, T); B = _mm256_maddubs_epi16(wx, B);
  return _mm256_add_epi16(_mm256_srai_epi16(_mm256_add_epi16(T, mul(_mm256_sub_epi16(B, T), wy)), 1), _mm256_set1_epi16(8192)); }
/* samples less than 2 texels apart, all in the same texture row: one load of 8 texels per row */
INL V fetch_wide(const uint8_t *t, int pitch, Pos uu, Pos vv) {
  __m128i iu = _mm_srai_epi32(uu, 16), iv = _mm_srai_epi32(vv, 16);
  if (_mm_movemask_epi8(_mm_cmpeq_epi32(iv, _mm_shuffle_epi32(iv, 0))) != 0xFFFF) return fetch(t, pitch, uu, vv);
  int a = _mm_cvtsi128_si32(iu), b = _mm_extract_epi32(iu, 3); if (b < a) a = b;
  const uint8_t *p = t + (ptrdiff_t)_mm_cvtsi128_si32(iv) * pitch + (ptrdiff_t)a * 4;
  __m256i i = _mm256_cvtepu32_epi64(_mm_sub_epi32(iu, _mm_set1_epi32(a))); i = _mm256_add_epi32(_mm256_or_si256(i, _mm256_slli_epi64(i, 32)), _mm256_set1_epi64x(1LL << 32));
  const V il = _mm256_setr_epi8(0, 4, 1, 5, 2, 6, 3, 7, 8, 12, 9, 13, 10, 14, 11, 15, 0, 4, 1, 5, 2, 6, 3, 7, 8, 12, 9, 13, 10, 14, 11, 15), bias = _mm256_set1_epi8((char)0x80);
  V T = _mm256_xor_si256(_mm256_shuffle_epi8(_mm256_permutevar8x32_epi32(ld(p), i), il), bias), B = _mm256_xor_si256(_mm256_shuffle_epi8(_mm256_permutevar8x32_epi32(ld(p + pitch), i), il), bias);
  const V sp = _mm256_setr_epi8(0, 1, 0, 1, 0, 1, 0, 1, 8, 9, 8, 9, 8, 9, 8, 9, 0, 1, 0, 1, 0, 1, 0, 1, 8, 9, 8, 9, 8, 9, 8, 9);
  __m128i f7 = _mm_and_si128(_mm_srli_epi32(uu, 9), _mm_set1_epi32(127)); f7 = _mm_add_epi32(_mm_sub_epi32(_mm_slli_epi32(f7, 8), f7), _mm_set1_epi32(128));
  V wx = _mm256_shuffle_epi8(_mm256_cvtepu32_epi64(f7), sp), wy = _mm256_shuffle_epi8(_mm256_cvtepu32_epi64(_mm_srli_epi32(_mm_and_si128(vv, _mm_set1_epi32(0xFF00)), 1)), sp);
  T = _mm256_maddubs_epi16(wx, T); B = _mm256_maddubs_epi16(wx, B);
  return _mm256_add_epi16(_mm256_srai_epi16(_mm256_add_epi16(T, mul(_mm256_sub_epi16(B, T), wy)), 1), _mm256_set1_epi16(8192)); }
/* fetch_near for a whole row whose positions all lie inside the texture. P = u, v of 4 samples side by side (one addition moves both), k = which sample has the smallest u and v.
   Samples in two neighbouring texture rows are read from three rows instead of one by one. */
#define ROW4(near_, dv) ((near_) == 1 && (dv) < 21000 && (dv) > -21000)      /* rows that may be drawn this way */
typedef __m256i Row;
INL Row row_set(int32_t u, int32_t v, int32_t du, int32_t dv) { return _mm256_add_epi32(_mm256_set1_epi64x((long long)(((uint64_t)(uint32_t)v << 32) | (uint32_t)u)), _mm256_setr_epi32(0, 0, du, dv, du * 2, dv * 2, du * 3, dv * 3)); }
INL Row row_go(int32_t du, int32_t dv) { return _mm256_set1_epi64x((long long)(((uint64_t)(uint32_t)(dv * 4) << 32) | (uint32_t)(du * 4))); }
INL Row row_least(int32_t du, int32_t dv) { const int u = du < 0 ? 6 : 0, v = dv < 0 ? 7 : 1; return _mm256_setr_epi32(u, v, u, v, u, v, u, v); }
#define row_add(a, b) _mm256_add_epi32(a, b)
#define row_at(a, n, go) _mm256_add_epi32(a, _mm256_mullo_epi32(go, _mm256_set1_epi32(n)))
/* the same for steps of less than 2 texels: 8 texels of every row */
INL V fetch8(const uint8_t *t, int pitch, Row P, Row k) {
  const __m256i i = _mm256_srai_epi32(P, 16), b = _mm256_permutevar8x32_epi32(i, k), rel = _mm256_sub_epi32(i, b); const long long z = _mm_cvtsi128_si64(_mm256_castsi256_si128(b)); const uint8_t *p = t + (ptrdiff_t)(z >> 32) * pitch + (ptrdiff_t)(int32_t)z * 4;
  const V il = _mm256_setr_epi8(0, 4, 1, 5, 2, 6, 3, 7, 8, 12, 9, 13, 10, 14, 11, 15, 0, 4, 1, 5, 2, 6, 3, 7, 8, 12, 9, 13, 10, 14, 11, 15), bias = _mm256_set1_epi8((char)0x80); const __m256i ctl = _mm256_add_epi32(_mm256_shuffle_epi32(rel, 0xA0), _mm256_set1_epi64x(1LL << 32));
#define R3(q) _mm256_permutevar8x32_epi32(_mm256_loadu_si256((const __m256i *)(q)), ctl)
  V T = R3(p), B = R3(p + pitch); const __m256i low = _mm256_set1_epi64x((long long)0xFFFFFFFF00000000ULL);
  { const V m = _mm256_shuffle_epi32(_mm256_cmpeq_epi32(rel, _mm256_set1_epi32(1)), 0xF5), C = R3(p + 2 * pitch); T = _mm256_blendv_epi8(T, B, m); B = _mm256_blendv_epi8(B, C, m); }
#undef R3
  T = _mm256_xor_si256(_mm256_shuffle_epi8(T, il), bias); B = _mm256_xor_si256(_mm256_shuffle_epi8(B, il), bias);
  __m256i f7 = _mm256_and_si256(_mm256_srli_epi32(P, 9), _mm256_set1_epi32(127)); f7 = _mm256_add_epi32(_mm256_sub_epi32(_mm256_slli_epi32(f7, 8), f7), _mm256_set1_epi32(128));
  const V sx = _mm256_setr_epi8(0, 1, 0, 1, 0, 1, 0, 1, 8, 9, 8, 9, 8, 9, 8, 9, 0, 1, 0, 1, 0, 1, 0, 1, 8, 9, 8, 9, 8, 9, 8, 9), sy = _mm256_setr_epi8(4, 5, 4, 5, 4, 5, 4, 5, 12, 13, 12, 13, 12, 13, 12, 13, 4, 5, 4, 5, 4, 5, 4, 5, 12, 13, 12, 13, 12, 13, 12, 13);
  const V wx = _mm256_shuffle_epi8(f7, sx), wy = _mm256_shuffle_epi8(_mm256_srli_epi32(_mm256_and_si256(P, _mm256_set1_epi32(0xFF00)), 1), sy);
  T = _mm256_maddubs_epi16(wx, T); B = _mm256_maddubs_epi16(wx, B);
  return _mm256_add_epi16(_mm256_srai_epi16(_mm256_add_epi16(T, mul(_mm256_sub_epi16(B, T), wy)), 1), _mm256_set1_epi16(8192)); }
INL V fetch4(const uint8_t *t, int pitch, Row P, Row k) {
  const __m256i i = _mm256_srai_epi32(P, 16), b = _mm256_permutevar8x32_epi32(i, k), rel = _mm256_sub_epi32(i, b); const long long z = _mm_cvtsi128_si64(_mm256_castsi256_si128(b)); const uint8_t *p = t + (ptrdiff_t)(z >> 32) * pitch + (ptrdiff_t)(int32_t)z * 4;
  const V rep = _mm256_setr_epi8(0, 0, 0, 0, 0, 0, 0, 0, 8, 8, 8, 8, 8, 8, 8, 8, 0, 0, 0, 0, 0, 0, 0, 0, 8, 8, 8, 8, 8, 8, 8, 8), il = _mm256_set1_epi64x(0x0703060205010400LL), bias = _mm256_set1_epi8((char)0x80);
  const V ctl = _mm256_add_epi8(_mm256_shuffle_epi8(_mm256_slli_epi32(rel, 2), rep), il);
#define R3(q) _mm256_shuffle_epi8(_mm256_broadcastsi128_si256(_mm_loadu_si128((const __m128i *)(q))), ctl)
  V T = R3(p), B = R3(p + pitch); const __m256i low = _mm256_set1_epi64x((long long)0xFFFFFFFF00000000ULL);
  { const V m = _mm256_shuffle_epi32(_mm256_cmpeq_epi32(rel, _mm256_set1_epi32(1)), 0xF5), C = R3(p + 2 * pitch); T = _mm256_blendv_epi8(T, B, m); B = _mm256_blendv_epi8(B, C, m); }
#undef R3
  T = _mm256_xor_si256(T, bias); B = _mm256_xor_si256(B, bias);
  __m256i f7 = _mm256_and_si256(_mm256_srli_epi32(P, 9), _mm256_set1_epi32(127)); f7 = _mm256_add_epi32(_mm256_sub_epi32(_mm256_slli_epi32(f7, 8), f7), _mm256_set1_epi32(128));
  const V sx = _mm256_setr_epi8(0, 1, 0, 1, 0, 1, 0, 1, 8, 9, 8, 9, 8, 9, 8, 9, 0, 1, 0, 1, 0, 1, 0, 1, 8, 9, 8, 9, 8, 9, 8, 9), sy = _mm256_setr_epi8(4, 5, 4, 5, 4, 5, 4, 5, 12, 13, 12, 13, 12, 13, 12, 13, 4, 5, 4, 5, 4, 5, 4, 5, 12, 13, 12, 13, 12, 13, 12, 13);
  const V wx = _mm256_shuffle_epi8(f7, sx), wy = _mm256_shuffle_epi8(_mm256_srli_epi32(_mm256_and_si256(P, _mm256_set1_epi32(0xFF00)), 1), sy);
  T = _mm256_maddubs_epi16(wx, T); B = _mm256_maddubs_epi16(wx, B);
  return _mm256_add_epi16(_mm256_srai_epi16(_mm256_add_epi16(T, mul(_mm256_sub_epi16(B, T), wy)), 1), _mm256_set1_epi16(8192)); }
INL void pairs(const int16_t *s, const int32_t *i, V *l, V *r) {      /* NP points and their right neighbours */
#define Q(k) _mm_loadu_si128((const __m128i *)(s + (ptrdiff_t)i[k] * 4))
  V a = _mm256_inserti128_si256(_mm256_castsi128_si256(Q(0)), Q(2), 1), b = _mm256_inserti128_si256(_mm256_castsi128_si256(Q(1)), Q(3), 1); *l = _mm256_unpacklo_epi64(a, b); *r = _mm256_unpackhi_epi64(a, b); }
#undef Q
static const int64_t MASK[8] = {-1, -1, -1, -1, 0, 0, 0, 0};
INL V first(int n) { return ld(MASK + 4 - n); }
#elif defined(__SSSE3__)
#include <tmmintrin.h>
#if defined(__SSE4_1__)
#include <smmintrin.h>
#endif
#define NP 2
typedef __m128i V;
INL V ld(const void *p) { return _mm_loadu_si128((const V *)p); }
INL void st(void *p, V a) { _mm_storeu_si128((V *)p, a); }
INL V add(V a, V b) { return _mm_adds_epi16(a, b); }
INL V sub(V a, V b) { return _mm_sub_epi16(a, b); }
INL V mul(V a, V b) { return _mm_mulhrs_epi16(a, b); }
INL V vmin(V a, V b) { return _mm_min_epi16(a, b); }
INL V vmax(V a, V b) { return _mm_max_epi16(a, b); }
INL V avg(V a, V b) { return _mm_avg_epu16(a, b); }
INL V shl(V a, int n) { return _mm_slli_epi16(a, n); }
INL V shr(V a, int n) { return _mm_srai_epi16(a, n); }
INL V set(int x) { return _mm_set1_epi16((short)x); }
INL V set4(int r, int g, int b, int a) { return _mm_setr_epi16(r, g, b, a, r, g, b, a); }
#define channel(a, k) _mm_shufflehi_epi16(_mm_shufflelo_epi16(a, (k) * 0x55), (k) * 0x55)
INL V alpha(V a) { return _mm_shuffle_epi8(a, _mm_setr_epi8(6, 7, 6, 7, 6, 7, 6, 7, 14, 15, 14, 15, 14, 15, 14, 15)); }
INL V and_(V a, V b) { return _mm_and_si128(a, b); }
INL V andnot(V a, V b) { return _mm_andnot_si128(a, b); }
INL V sel(V m, V a, V b) { return _mm_or_si128(_mm_and_si128(m, a), _mm_andnot_si128(m, b)); }
INL int zero(V a) { return _mm_movemask_epi8(_mm_cmpeq_epi16(a, _mm_setzero_si128())) == 0xFFFF; }
INL int full(V a) { return _mm_movemask_epi8(_mm_cmpeq_epi16(a, _mm_set1_epi16(ONE))) == 0xFFFF; }
INL V from8(const uint8_t *p) { return _mm_slli_epi16(_mm_unpacklo_epi8(_mm_loadl_epi64((const V *)p), _mm_setzero_si128()), 6); }
INL V sum2(V a, V b) { return _mm_avg_epu16(_mm_unpacklo_epi64(a, b), _mm_unpackhi_epi64(a, b)); }
#define NP8 4
INL void to8(uint8_t *d, const int16_t *s, int bgr) {
  V r = _mm_set1_epi16(32), p = _mm_packus_epi16(_mm_srai_epi16(_mm_adds_epi16(ld(s), r), 6), _mm_srai_epi16(_mm_adds_epi16(ld(s + 8), r), 6));
  if (bgr) p = _mm_shuffle_epi8(p, _mm_setr_epi8(2, 1, 0, 3, 6, 5, 4, 7, 10, 9, 8, 11, 14, 13, 12, 15));
  st(d, _mm_or_si128(p, _mm_set1_epi32((int)0xFF000000))); }
typedef struct { int32_t p[2]; } Pos;
INL Pos pos(int32_t a, int32_t d) { Pos p = {{a, a + d}}; return p; }
INL Pos posn(const int32_t *q) { Pos p = {{q[0], q[1]}}; return p; }
INL Pos at(int32_t a, Pos s) { Pos p = {{a + s.p[0], a + s.p[1]}}; return p; }
INL Pos next(Pos a, int32_t d) { Pos p = {{a.p[0] + d * 2, a.p[1] + d * 2}}; return p; }
INL Pos within(Pos a, int32_t m) { for (int i = 0; i < 2; i++) a.p[i] = a.p[i] < 0 ? 0 : a.p[i] > m ? m : a.p[i]; return a; }
INL V fetch(const uint8_t *t, int pitch, Pos uu, Pos vv) {
  const int32_t *u = uu.p, *v = vv.p;
  const uint8_t *a = t + (ptrdiff_t)(v[0] >> 16) * pitch + (u[0] >> 16) * 4, *b = t + (ptrdiff_t)(v[1] >> 16) * pitch + (u[1] >> 16) * 4;
#define Q(x) _mm_loadl_epi64((const V *)(x))
  const V il = _mm_setr_epi8(0, 4, 1, 5, 2, 6, 3, 7, 8, 12, 9, 13, 10, 14, 11, 15), bias = _mm_set1_epi8((char)0x80);
  V T = _mm_xor_si128(_mm_shuffle_epi8(_mm_unpacklo_epi64(Q(a), Q(b)), il), bias), B = _mm_xor_si128(_mm_shuffle_epi8(_mm_unpacklo_epi64(Q(a + pitch), Q(b + pitch)), il), bias);
#undef Q
  int f0 = (u[0] >> 9) & 127, f1 = (u[1] >> 9) & 127; const V sp = _mm_setr_epi8(0, 1, 0, 1, 0, 1, 0, 1, 2, 3, 2, 3, 2, 3, 2, 3);
  V wx = _mm_shuffle_epi8(_mm_cvtsi32_si128((f0 * 255 + 128) | (f1 * 255 + 128) << 16), sp), wy = _mm_shuffle_epi8(_mm_cvtsi32_si128((v[0] & 0xFF00) >> 1 | ((v[1] & 0xFF00) >> 1) << 16), sp);
  T = _mm_maddubs_epi16(wx, T); B = _mm_maddubs_epi16(wx, B);
  return _mm_add_epi16(_mm_srai_epi16(_mm_add_epi16(T, mul(_mm_sub_epi16(B, T), wy)), 1), _mm_set1_epi16(8192)); }
#define fetch_near fetch
#define fetch_wide fetch
#if defined(__SSE4_1__)
/* a whole row whose positions all lie inside the texture: u, v of both samples side by side, one addition moves them */
#define ROW4(near_, dv) 1
typedef __m128i Row;
INL Row row_set(int32_t u, int32_t v, int32_t du, int32_t dv) { return _mm_setr_epi32(u, v, u + du, v + dv); }
INL Row row_go(int32_t du, int32_t dv) { return _mm_setr_epi32(du * 2, dv * 2, du * 2, dv * 2); }
INL Row row_least(int32_t du, int32_t dv) { (void)du; (void)dv; return _mm_setzero_si128(); }
#define row_add(a, b) _mm_add_epi32(a, b)
#if defined(__SSE4_1__)
#define row_at(a, n, go) _mm_add_epi32(a, _mm_mullo_epi32(go, _mm_set1_epi32(n)))
#endif
INL V fetch4(const uint8_t *t, int pitch, Row P, Row k) { (void)k;
  const V i = _mm_srai_epi32(P, 16); const long long x = _mm_cvtsi128_si64(i), y = _mm_extract_epi64(i, 1); const uint8_t *a = t + (ptrdiff_t)(x >> 32) * pitch + (ptrdiff_t)(int32_t)x * 4, *b = t + (ptrdiff_t)(y >> 32) * pitch + (ptrdiff_t)(int32_t)y * 4;
  const V il = _mm_setr_epi8(0, 4, 1, 5, 2, 6, 3, 7, 8, 12, 9, 13, 10, 14, 11, 15), bias = _mm_set1_epi8((char)0x80);
#define R2(p, q) _mm_xor_si128(_mm_shuffle_epi8(_mm_castps_si128(_mm_loadh_pi(_mm_castsi128_ps(_mm_loadl_epi64((const V *)(p))), (const __m64 *)(q))), il), bias)
  V T = R2(a, b), B = R2(a + pitch, b + pitch);
#undef R2
  V f7 = _mm_and_si128(_mm_srli_epi32(P, 9), _mm_set1_epi32(127)); f7 = _mm_add_epi32(_mm_sub_epi32(_mm_slli_epi32(f7, 8), f7), _mm_set1_epi32(128));
  const V wx = _mm_shuffle_epi8(f7, _mm_setr_epi8(0, 1, 0, 1, 0, 1, 0, 1, 8, 9, 8, 9, 8, 9, 8, 9)), wy = _mm_shuffle_epi8(_mm_srli_epi32(_mm_and_si128(P, _mm_set1_epi32(0xFF00)), 1), _mm_setr_epi8(4, 5, 4, 5, 4, 5, 4, 5, 12, 13, 12, 13, 12, 13, 12, 13));
  T = _mm_maddubs_epi16(wx, T); B = _mm_maddubs_epi16(wx, B);
  return _mm_add_epi16(_mm_srai_epi16(_mm_add_epi16(T, mul(_mm_sub_epi16(B, T), wy)), 1), _mm_set1_epi16(8192)); }
#endif
INL void pairs(const int16_t *s, const int32_t *i, V *l, V *r) { V a = ld(s + (ptrdiff_t)i[0] * 4), b = ld(s + (ptrdiff_t)i[1] * 4); *l = _mm_unpacklo_epi64(a, b); *r = _mm_unpackhi_epi64(a, b); }
static const int64_t MASK[4] = {-1, -1, 0, 0};
INL V first(int n) { return ld(MASK + 2 - n); }
#elif defined(__ARM_NEON)
#include <arm_neon.h>
#define NP 2
typedef int16x8_t V;
INL V ld(const void *p) { return vreinterpretq_s16_u8(vld1q_u8((const uint8_t *)p)); }
INL void st(void *p, V a) { vst1q_u8((uint8_t *)p, vreinterpretq_u8_s16(a)); }
INL V add(V a, V b) { return vqaddq_s16(a, b); }
INL V sub(V a, V b) { return vsubq_s16(a, b); }
INL V mul(V a, V b) { return vqrdmulhq_s16(a, b); }
INL V vmin(V a, V b) { return vminq_s16(a, b); }
INL V vmax(V a, V b) { return vmaxq_s16(a, b); }
INL V avg(V a, V b) { return vreinterpretq_s16_u16(vrhaddq_u16(vreinterpretq_u16_s16(a), vreinterpretq_u16_s16(b))); }
INL V shl(V a, int n) { return vshlq_s16(a, vdupq_n_s16((int16_t)n)); }
INL V shr(V a, int n) { return vshlq_s16(a, vdupq_n_s16((int16_t)-n)); }
INL V set(int x) { return vdupq_n_s16((int16_t)x); }
INL V set4(int r, int g, int b, int a) { int16_t q[8] = {r, g, b, a, r, g, b, a}; return vld1q_s16(q); }
#define channel(a, k) vcombine_s16(vdup_laneq_s16(a, k), vdup_laneq_s16(a, (k) + 4))
INL V alpha(V a) { static const uint8_t k[16] = {6, 7, 6, 7, 6, 7, 6, 7, 14, 15, 14, 15, 14, 15, 14, 15}; return vreinterpretq_s16_u8(vqtbl1q_u8(vreinterpretq_u8_s16(a), vld1q_u8(k))); }
INL V and_(V a, V b) { return vandq_s16(a, b); }
INL V andnot(V a, V b) { return vbicq_s16(b, a); }
INL V sel(V m, V a, V b) { return vbslq_s16(vreinterpretq_u16_s16(m), a, b); }
INL int zero(V a) { return vmaxvq_u16(vreinterpretq_u16_s16(a)) == 0; }
INL int full(V a) { return vminvq_u16(vceqq_s16(a, vdupq_n_s16(ONE))) == 0xFFFF; }
INL V from8(const uint8_t *p) { return vreinterpretq_s16_u16(vshll_n_u8(vld1_u8(p), 6)); }
INL V lo64(V a, V b) { return vcombine_s16(vget_low_s16(a), vget_low_s16(b)); }
INL V hi64(V a, V b) { return vcombine_s16(vget_high_s16(a), vget_high_s16(b)); }
INL V sum2(V a, V b) { return avg(lo64(a, b), hi64(a, b)); }
#define NP8 4
INL void to8(uint8_t *d, const int16_t *s, int bgr) {
  uint8x16_t p = vcombine_u8(vqrshrun_n_s16(vld1q_s16(s), 6), vqrshrun_n_s16(vld1q_s16(s + 8), 6)); static const uint8_t k[16] = {2, 1, 0, 3, 6, 5, 4, 7, 10, 9, 8, 11, 14, 13, 12, 15};
  if (bgr) p = vqtbl1q_u8(p, vld1q_u8(k));
  vst1q_u8(d, vorrq_u8(p, vreinterpretq_u8_u32(vdupq_n_u32(0xFF000000u)))); }
typedef int32x2_t Pos;
INL Pos pos(int32_t a, int32_t d) { const int32_t q[2] = {a, a + d}; return vld1_s32(q); }
INL Pos posn(const int32_t *q) { return vld1_s32(q); }
INL Pos at(int32_t a, Pos s) { return vadd_s32(vdup_n_s32(a), s); }
INL Pos next(Pos a, int32_t d) { return vadd_s32(a, vdup_n_s32(d * 2)); }
INL Pos within(Pos a, int32_t m) { return vmin_s32(vmax_s32(a, vdup_n_s32(0)), vdup_n_s32(m)); }
/* the horizontal step with bytes and weights of 1/128, the vertical one with 15 bits, as in the AVX2 version */
INL V fetch(const uint8_t *t, int pitch, Pos uu, Pos vv) {
  const int32x2_t o = vmla_n_s32(vshl_n_s32(vshr_n_s32(uu, 16), 2), vshr_n_s32(vv, 16), pitch); const uint8_t *a = t + vget_lane_s32(o, 0), *b = t + vget_lane_s32(o, 1);
  const uint32x2_t a0 = vreinterpret_u32_u8(vld1_u8(a)), b0 = vreinterpret_u32_u8(vld1_u8(b)), a1 = vreinterpret_u32_u8(vld1_u8(a + pitch)), b1 = vreinterpret_u32_u8(vld1_u8(b + pitch));
  const uint8x8_t r = vreinterpret_u8_u32(vmul_n_u32(vand_u32(vreinterpret_u32_s32(vshr_n_s32(uu, 9)), vdup_n_u32(127)), 0x01010101u)), l = vsub_u8(vdup_n_u8(128), r);
  const int16x8_t T = vreinterpretq_s16_u16(vmlal_u8(vmull_u8(vreinterpret_u8_u32(vtrn1_u32(a0, b0)), l), vreinterpret_u8_u32(vtrn2_u32(a0, b0)), r)), B = vreinterpretq_s16_u16(vmlal_u8(vmull_u8(vreinterpret_u8_u32(vtrn1_u32(a1, b1)), l), vreinterpret_u8_u32(vtrn2_u32(a1, b1)), r));
  const int16x4_t f = vreinterpret_s16_s32(vshr_n_s32(vand_s32(vv, vdup_n_s32(0xFF00)), 1)); const int16x8_t w = vcombine_s16(vdup_lane_s16(f, 0), vdup_lane_s16(f, 2));
  return vshrq_n_s16(vaddq_s16(T, vqrdmulhq_s16(vsubq_s16(B, T), w)), 1); }
#define fetch_near fetch
#define fetch_wide fetch
INL void pairs(const int16_t *s, const int32_t *i, V *l, V *r) { V a = ld(s + (ptrdiff_t)i[0] * 4), b = ld(s + (ptrdiff_t)i[1] * 4); *l = lo64(a, b); *r = hi64(a, b); }
static const int64_t MASK[4] = {-1, -1, 0, 0};
INL V first(int n) { return ld(MASK + 2 - n); }
#else
#error "needs SSSE3, AVX2 or NEON"
#endif
#if defined(__AVX2__)
INL int covered(V a) { return (~_mm256_movemask_epi8(_mm256_cmpeq_epi16(a, _mm256_set1_epi16(ONE))) & 0xC0C0C0C0) == 0; }
#elif defined(__SSSE3__)
INL int covered(V a) { return (~_mm_movemask_epi8(_mm_cmpeq_epi16(a, _mm_set1_epi16(ONE))) & 0xC0C0) == 0; }
#else
INL int covered(V a) { return full(alpha(a)); }
#endif
/* opacity of all points at least ONE - 12 (less than a fifth of one of 255 levels is missing). Where a soft edge lies over an opaque part the sum ends a little beside ONE by rounding */
#if defined(__AVX2__)
INL int hides(V a) { return (~_mm256_movemask_epi8(_mm256_cmpgt_epi16(a, _mm256_set1_epi16(ONE - 13))) & 0xC0C0C0C0) == 0; }
#elif defined(__SSSE3__)
INL int hides(V a) { return (~_mm_movemask_epi8(_mm_cmpgt_epi16(a, _mm_set1_epi16(ONE - 13))) & 0xC0C0) == 0; }
#else
INL int hides(V a) { return covered(vmax(a, set(ONE - 13))) ? 1 : covered(vmin(vmax(add(a, set(12)), set(0)), set(ONE))); }
#endif
INL V unit(V a) { return vmin(add(add(a, a), shr(a, 7)), set(32767)); }      /* 0..ONE -> 0..32767, factor for mul() */
INL int k15(double x) { int v = (int)lrint(x * 32768.0); return v < 0 ? 0 : v > 32767 ? 32767 : v; }

/* ---- orders ---- */
enum { O_BG = 1, O_MIXBG, O_FLOAT, O_FULL, O_SPRITE, O_COVER, O_ROWS, O_COLS, O_OVER, O_GRAY, O_CLAMP, O_ZOOM, O_SHIFT, O_PATCH, O_PROG, O_DOTS, O_LAYER, O_TINTED };
typedef struct { float x[3], y[3], ux, uy, vx, vy, u, v, s02, s01, s12; int32_t run, y0, y1, x0, x1; uint8_t in, turned, safe, flat, near_; } Tri;      /* u, v: texture position at the first corner */
typedef struct { int add, tint; int16_t c[4]; float cf[4]; } Run;
typedef struct { int32_t op; int32_t i[6]; double f[12]; const void *p, *q; int64_t tw, th; const uint8_t *q2;      /* q2: the texture with columns and rows exchanged */
  const float *vt; const uint32_t *ix; const double *runs; double tr[3], page[2]; int nv, nr; uint8_t *has;      /* a figure as it was handed over (stays borrowed until soft_run) */
  Tri *tri; int ntri; Run *run; int *bin, *bstart; int x0, x1, ss; } Order;      /* ss: samples per picture point and direction of a figure, 2 or 1 */
typedef struct Job Job;
#define RING 4      /* strips below a zoom or shift that a thread keeps */
typedef struct { int16_t *ss; int *lo, *hi; int16_t *row, *ring; int have[RING]; uint64_t *hid; } Local;      /* hid: one bit for NP samples of a row side by side that are covered completely, by a later opaque piece (text box) or by parts further in front */
#define MAXO 256
typedef struct { void *p; size_t n; } Room;      /* memory that stays from picture to picture */
struct Job { int W, H, n; Order o[MAXO]; int16_t *full, *other; uint8_t *out; int bgr, keep, c0, c1, b0, lens, step, samples; Local loc[64];      /* lens: number of the zoom or shift whose source is drawn strip by strip when it is needed (soft_lens), or -1 */
  int bands; uint8_t *turned, *has; Room room[MAXO], bins[MAXO]; int figures; volatile int fnext, fdone; };

static struct { Mutex m, tiles; Cond go, done; int threads, started, gen, running, open; volatile int next; Job *job; void (*each)(void *, int); void *what; int count; } P;

/* ---- figures ---- */
#define at_n(P_, n_, d_) at((n_) * NP * (d_), P_)      /* the positions n groups further on */
INL int up(double x) { return 16384 - (int)(16384.5 - x); }      /* first sample whose middle lies at or behind x */

/* Figures are drawn from the front to the back: a new part only shows through what is not yet covered (same result as back to front, but hidden points cost nothing). */
INL void put(int16_t *d, V b, V s, int addb, V m, int masked) {
  if (addb) s = and_(s, set4(-1, -1, -1, 0));
  if (masked) s = and_(s, m);
  if (!zero(b)) s = sub(s, mul(s, unit(alpha(b))));
  st(d, add(b, s)); }

/* ColorConvert (HSV) of the magic effects, see magic_colour.py: f = 3 x 3 matrix, a, b, s. Matrix, brightness and saturation together are one matrix M and one offset D per colour, only then the result is limited to 0..1.
   Calculated with 1 / 2^n of the values so that they fit into 16 bits. */
typedef struct { V c[3], d; int n; } Magic;
INL Magic magic_set(const double *f) { double M[3][4], L[4]; Magic m; for (int k = 0; k < 3; k++) { for (int c = 0; c < 3; c++) M[k][c] = f[9] * f[k * 3 + c]; M[k][3] = f[10]; }
  for (int c = 0; c < 4; c++) L[c] = M[0][c] * 0.39 + M[1][c] * 0.59 + M[2][c] * 0.11;
  double most = 0; for (int k = 0; k < 3; k++) { double z = 0; for (int c = 0; c < 4; c++) { M[k][c] = L[c] + f[11] * (M[k][c] - L[c]); z += fabs(M[k][c]); } if (z > most) most = z; }
  m.n = 0; while (most >= 1.9 * (1 << m.n)) m.n++; const double q = 1.0 / (1 << m.n);      /* 1.9 * 16320 still fits */
  int bad = 0; for (int k = 0; k < 3; k++) for (int c = 0; c < 3; c++) if (fabs(M[k][c]) * q >= 1) bad = 1; if (bad) m.n++; const double p = 1.0 / (1 << m.n);
  for (int c = 0; c < 3; c++) m.c[c] = set4((int)lrint(M[0][c] * p * 32768 > 32767 ? 32767 : M[0][c] * p * 32768), (int)lrint(M[1][c] * p * 32768 > 32767 ? 32767 : M[1][c] * p * 32768), (int)lrint(M[2][c] * p * 32768 > 32767 ? 32767 : M[2][c] * p * 32768), 0);
  m.d = set4((int)lrint(M[0][3] * p * ONE), (int)lrint(M[1][3] * p * ONE), (int)lrint(M[2][3] * p * ONE), 0); return m; }
INL V magic(V s, const Magic *m, V tint) { s = mul(s, tint); V y = add(add(mul(channel(s, 0), m->c[0]), mul(channel(s, 1), m->c[1])), add(mul(channel(s, 2), m->c[2]), m->d));
  y = vmax(y, set(0)); for (int i = 0; i < m->n; i++) y = add(y, y); y = vmin(y, set(ONE)); return add(and_(y, set4(-1, -1, -1, 0)), and_(s, set4(0, 0, 0, -1))); }

/* row of a triangle with positions outside the texture or with a magic colour: every position is limited, one step at a time */
static void slow_row(const Order *o, const Run *r, int16_t *d, int n, double u, double v, double ux, double vx) {
  Magic mf; if (o->i[3]) mf = magic_set(o->f);
  const uint8_t *t = (const uint8_t *)o->q; int pitch = (int)o->tw * 4; double w = (double)(o->i[4]) - 1e-3, h = (double)(o->i[5]) - 1e-3; int32_t U[NP], Z[NP]; V tint = set4(r->c[0], r->c[1], r->c[2], r->c[3]);
  for (int x = 0; x < n; x += NP) { int m = n - x < NP ? n - x : NP;
    for (int i = 0; i < NP; i++) { double a = u + ux * (x + i), b = v + vx * (x + i); a = a < 0 ? 0 : a > w ? w : a; b = b < 0 ? 0 : b > h ? h : b; U[i] = (int32_t)(a * 65536.0); Z[i] = (int32_t)(b * 65536.0); }
    V s = fetch(t, pitch, posn(U), posn(Z));
    if (o->i[3]) s = magic(s, &mf, tint); else if (r->tint) s = mul(s, tint);
    put(d + x * 4, ld(d + x * 4), s, r->add, first(m), m < NP); } }

/* all rows of one triangle inside a strip; addb and tinted are constants in every use, so each case gets its own fast loop. Samples are drawn in groups of NP that begin at multiples of NP; what is hidden already is jumped over by the bits of hid. */
#define WORDS(W2) (((W2) / NP + 64) / 64 + 1)
INL void rows(const Order *o, const Tri *t, const Run *r, Local *l, int y0, int a, int e, int W2, int C0, int C1, int pt, int addb, int tinted, int close_) {
  const int turned = t->turned; const uint8_t *tex = turned ? o->q2 : (const uint8_t *)o->q; const int pitch = (int)(turned ? o->th : o->tw) * 4; const V tint = set4(r->c[0], r->c[1], r->c[2], r->c[3]); const int fast = t->in && !o->i[3];
  const int32_t du = (int32_t)(t->ux * 65536.0f), dv = (int32_t)(t->vx * 65536.0f), mu = o->i[turned ? 5 : 4] * 65536 - 64, mv = o->i[turned ? 4 : 5] * 65536 - 64;      /* the steps are cut to 1/65536 texel: over 4000 samples less than 1/16 texel */
  const V rgb = set4(-1, -1, -1, 0);
  Magic mf; int blank = 0; if (o->i[3]) { mf = magic_set(o->f); blank = zero(magic(set(0), &mf, tint)); }      /* blank: what is transparent stays without colour */
  /* first the limits of all rows (the processor calculates several at once and knows the row lengths early), then the points */
  int X0[BAND * 2 + 8], X1[BAND * 2 + 8]; const int cnt = e - a, cnt8 = (cnt + 7) & ~7, words = WORDS(W2);
  const float ax = t->x[0], ay = t->y[0], bx = t->x[1], by = t->y[1], s02 = t->s02, s01 = t->s01, s12 = t->s12, c0 = (float)C0, c1 = (float)C1;
  for (int k = 0; k < cnt8; k++) { const float yc = (float)(a + k) + 0.5f, xa = ax + (yc - ay) * s02, p = ax + (yc - ay) * s01, q = bx + (yc - by) * s12, xb = yc < by ? p : q; float lo = xa < xb ? xa : xb, hi = xa < xb ? xb : xa;
    lo = ceilf(lo - 0.5f); hi = ceilf(hi - 0.5f); lo = lo < c0 ? c0 : lo; lo = lo > c1 ? c1 : lo; hi = hi < c0 ? c0 : hi; hi = hi > c1 ? c1 : hi; X0[k] = (int)lo; X1[k] = (int)hi; }      /* the first sample whose middle lies at or behind the edge */
  for (int k = 0; k < cnt; k++) { const int x0 = X0[k], x1 = X1[k], i = a + k - y0; if (x1 <= x0) continue;
    uint64_t *hid = l->hid + (size_t)i * words; const int g0 = x0 / NP, g1 = (x1 - 1) / NP, w0 = g0 >> 6, w1 = g1 >> 6; int seen = 0;
    int16_t *d = l->ss + (size_t)i * pt; Pos U, Z;
#if defined(ROW4)
    Row P0, go = row_go(du, dv), kk = row_least(du, dv);
#endif
    for (int w = w0; w <= w1; w++) { uint64_t m = ~hid[w]; if (w == w0) m &= ~0ull << (g0 & 63); if (w == w1) m &= ~0ull >> (63 - (g1 & 63)); if (!m) continue; uint64_t done = 0;
      if (!seen) { seen = 1; const float xc = (float)(g0 * NP) + 0.5f - ax, yc = (float)(a + k) + 0.5f - ay, u = t->u + t->ux * xc + t->uy * yc, v = t->v + t->vx * xc + t->vy * yc;
        l->lo[i] = x0 < l->lo[i] ? x0 : l->lo[i]; l->hi[i] = x1 > l->hi[i] ? x1 : l->hi[i];
        if (!t->in) { slow_row(o, r, d + (size_t)x0 * 4, x1 - x0, u + t->ux * (x0 - g0 * NP), v + t->vx * (x0 - g0 * NP), t->ux, t->vx); break; }
        const int32_t u0 = (int32_t)(u * 65536.0f), v0 = (int32_t)(v * 65536.0f);
#if defined(ROW4)
        P0 = row_set(u0, v0, du, dv);
#endif
        U = pos(u0, du); Z = pos(v0, dv); }
      do { int g = __builtin_ctzll(m); const uint64_t rest = ~(m >> g); const int len = rest ? __builtin_ctzll(rest) : 64; m = len + g >= 64 ? 0 : m & ~0ull << (g + len); g += w * 64;
#define GROUPS(FETCH, GO) for (int q = g; q < g + len; q++, GO) { int16_t *D = d + (size_t)q * NP * 4; const V b = ld(D); V s = FETCH; if (tinted) s = mul(s, tint); if (addb) s = and_(s, rgb); \
          if (q == g0) s = andnot(first(x0 - g0 * NP), s); if (q == g1) s = and_(s, first(x1 - g1 * NP)); s = add(b, sub(s, mul(s, unit(alpha(b))))); st(D, s); done |= (uint64_t)hides(s) << (q & 63); }
        if (!fast) { Pos A = at_n(U, g - g0, du), B = at_n(Z, g - g0, dv);      /* magic colour */
          for (int q = g; q < g + len; q++, A = next(A, du), B = next(B, dv)) { int16_t *D = d + (size_t)q * NP * 4; const V b = ld(D); V s = fetch(tex, pitch, within(A, mu), within(B, mv)); if (blank && zero(s)) continue; V k_ = set(-1); if (q == g0) k_ = andnot(first(x0 - g0 * NP), k_); if (q == g1) k_ = and_(k_, first(x1 - g1 * NP)); put(D, b, magic(s, &mf, tint), addb, k_, 1); done |= (uint64_t)hides(ld(D)) << (q & 63); }
          continue; }
#if defined(ROW4)
#if defined(__AVX2__)
        if (t->safe && close_ == 1 && t->flat) { Row P = row_at(P0, g - g0, go); GROUPS(fetch4(tex, pitch, P, kk), P = row_add(P, go)) continue; }
        if (t->safe && close_ == 2 && t->flat) { Row P = row_at(P0, g - g0, go); GROUPS(fetch8(tex, pitch, P, kk), P = row_add(P, go)) continue; }
#else
        if (t->safe) { Row P = row_at(P0, g - g0, go); GROUPS(fetch4(tex, pitch, P, kk), P = row_add(P, go)) continue; }
#endif
#endif
        Pos A = at_n(U, g - g0, du), B = at_n(Z, g - g0, dv);
        if (t->safe) { GROUPS(fetch(tex, pitch, A, B), (A = next(A, du), B = next(B, dv))) } else GROUPS(fetch(tex, pitch, within(A, mu), within(B, mv)), (A = next(A, du), B = next(B, dv)))
      } while (m);
      hid[w] |= done; } } }
#undef GROUPS

/* one row of a figure with soft edge (mode 1, mk = how much opacity is taken away at every point), grey (2) or both (5: first the edge, then the grey on its result, as story_render.mask_gray); several points at a time */
#define EB 32
static void edge_row(int mode, float a, float tone, float S, float fill, const float *mk, const int16_t *p, const int16_t *q, int16_t *d, int x0, int x1, int ss) {
  for (int s = x0; s < x1; s += EB) { const int n = x1 - s < EB ? x1 - s : EB; float c[4][EB], r[4][EB]; int16_t u[EB * 4], e[EB * 4]; int32_t any = 0;
    for (int i = 0; i < n * 4; i++) e[i] = d[s * 4 + i];
    for (int i = 0; i < n; i++) for (int k = 0; k < 4; k++) { const int j = (s + i) * 4 * ss + k; const int z = ss == 1 ? p[j] * 4 : p[j] + p[j + 4] + q[j] + q[j + 4]; any |= z; u[i * 4 + k] = (int16_t)(z > 4 * ONE ? 4 * ONE - 32768 : z - 32768); }      /* 4 * ONE = 65280 fits after the shift */
    if (!any) continue;
    for (int i = n * 4; i < EB * 4; i++) { u[i] = -32768; e[i] = 0; }
    for (int i = 0; i < EB; i++) { c[0][i] = (float)(u[i * 4] + 32768) * (0.25f / ONE); c[1][i] = (float)(u[i * 4 + 1] + 32768) * (0.25f / ONE); c[2][i] = (float)(u[i * 4 + 2] + 32768) * (0.25f / ONE); c[3][i] = (float)(u[i * 4 + 3] + 32768) * (0.25f / ONE); }
    if (mode != 2) { float m[EB]; for (int i = 0; i < EB; i++) m[i] = i < n ? mk[s + i] : 0;
      for (int i = 0; i < EB; i++) { const float f = a - m[i] > 0 ? a - m[i] : 0, t = tone * c[3][i] * f, w = c[3][i] * a - m[i]; r[0][i] = c[0][i] * t; r[1][i] = c[1][i] * t; r[2][i] = c[2][i] * t; r[3][i] = w > 0 ? w : 0; } }
    else for (int i = 0; i < EB; i++) { const float cv = c[3][i] * a, t = tone * cv; r[0][i] = c[0][i] * t; r[1][i] = c[1][i] * t; r[2][i] = c[2][i] * t; r[3][i] = cv; }
    if (mode != 1) for (int i = 0; i < EB; i++) { float L = r[0][i] * 0.3f + r[1][i] * 0.6f + r[2][i] * 0.1f - 0.04f; L = L < 0 ? 0 : L; float g0 = L + S * r[3][i], g2 = L - S * r[3][i]; g0 = g0 > 1 ? 1 : g0; g2 = g2 < 0 ? 0 : g2;
      r[0][i] = g0 * fill + r[0][i] * (1 - fill); r[1][i] = L * fill + r[1][i] * (1 - fill); r[2][i] = g2 * fill + r[2][i] * (1 - fill); }
    for (int i = 0; i < EB; i++) { const float w = 1 - r[3][i]; for (int k = 0; k < 3; k++) { float z = (float)e[i * 4 + k] * w + r[k][i] * ONE; z = z > 32767 ? 32767 : z; e[i * 4 + k] = (int16_t)(int32_t)rintf(z); } }
    memcpy(d + (size_t)s * 4, e, (size_t)n * 8); } }

static void sprite_band(Job *J, Order *o, Local *l, int16_t *fr, int b) {
  const int ss = o->ss, W2 = J->W * ss, H2 = J->H * ss, y0 = b * BAND * ss, pt = (W2 + 16) * 4; int y1 = y0 + BAND * ss; if (y1 > H2) y1 = H2;
  if (o->bstart[b] == o->bstart[b + 1]) return;
  const int words = WORDS(W2); for (int i = 0; i < BAND * 2; i++) { l->lo[i] = 1 << 30; l->hi[i] = -1; } memset(l->hid, 0, sizeof(uint64_t) * words * BAND * 2);
  const int below = J->lens >= 0 && o < J->o + J->lens, C0 = J->lens >= 0 && !below ? 0 : J->c0 * ss, C1 = J->lens >= 0 && !below ? W2 : J->c1 * ss;
  for (const Order *q = o + 1; q < J->o + (below ? J->lens : J->n); q++) if (q->op == O_PATCH && q->q && q->f[0] >= 0.99999) { const int32_t *h = (const int32_t *)q->q;
    for (int i = 0; i < BAND; i++) { int y = b * BAND + i - q->i[1]; if (y < 0 || y >= q->i[3] || h[y * 2 + 1] <= h[y * 2]) continue; int ga = ((h[y * 2] + q->i[0]) * ss + NP - 1) / NP, gb = (h[y * 2 + 1] + q->i[0]) * ss / NP; ga = ga < 0 ? 0 : ga; gb = gb > W2 / NP ? W2 / NP : gb; for (int j = 0; j < ss; j++) for (int g = ga; g < gb; g++) l->hid[(size_t)(i * ss + j) * words + (g >> 6)] |= 1ull << (g & 63); }
    break; }
  for (int k = o->bstart[b + 1] - 1; k >= o->bstart[b]; k--) { const Tri *t = &o->tri[o->bin[k]]; const Run *r = &o->run[t->run];
    int a = t->y0 > y0 ? t->y0 : y0, e = t->y1 < y1 ? t->y1 : y1;
    /* everything where the triangle may lie is hidden already: most triangles of large figures end here */
    { const int xa = t->x0 < C0 ? C0 : t->x0, xe = t->x1 > C1 ? C1 : t->x1; if (xe <= xa) continue; const int g0 = xa / NP, g1 = (xe - 1) / NP, w0 = g0 >> 6, w1 = g1 >> 6; uint64_t open_ = 0;
      for (int w = w0; w <= w1; w++) { uint64_t u = ~0ull; const uint64_t *h = l->hid + (size_t)(a - y0) * words + w; for (int i = a; i < e; i++, h += words) u &= *h; u = ~u; if (w == w0) u &= ~0ull << (g0 & 63); if (w == w1) u &= ~0ull >> (63 - (g1 & 63)); open_ |= u; }
      if (!open_) continue; }
    const int close_ = t->near_;
#define ROWS_(A, T) do { if (close_ == 1) rows(o, t, r, l, y0, a, e, W2, C0, C1, pt, A, T, 1); else if (close_) rows(o, t, r, l, y0, a, e, W2, C0, C1, pt, A, T, 2); else rows(o, t, r, l, y0, a, e, W2, C0, C1, pt, A, T, 0); } while (0)
    if (r->add) { if (r->tint) ROWS_(1, 1); else ROWS_(1, 0); } else if (r->tint) ROWS_(0, 1); else ROWS_(0, 0); }
#undef ROWS_
  /* mean of 2 x 2 samples, then into the picture */
  int mode = o->i[0]; float a = (float)o->i[1] / 1e6f, tone = (float)o->i[2] / 1e6f; V Vk = set4(k15(a), k15(a), k15(a), k15(a)), lim = set(ONE); int unita = a >= 0.99999f;
  for (int i = 0; i < y1 - y0; i += ss) { const int j = i + ss - 1; int lo = l->lo[i] < l->lo[j] ? l->lo[i] : l->lo[j], hi = l->hi[i] > l->hi[j] ? l->hi[i] : l->hi[j]; if (hi < 0) continue;
    int x0 = lo / ss, x1 = (hi + ss - 1) / ss; int16_t *p = l->ss + (size_t)i * pt, *q = p + (ss - 1) * pt, *d = fr + (size_t)(i / ss) * J->W * 4; int yy = b * BAND + i / ss; (void)yy;
    if (mode == 0 || mode == 3 || mode == 4) { V T = set4(k15(tone), k15(tone), k15(tone), 32767); int tt = tone < 0.99999f; int16_t tmp[NP * 4];
      for (int x = x0; x < x1; x += NP) {
        V c = ss == 1 ? vmin(ld(p + x * 4), lim) : vmin(sum2(avg(ld(p + x * 8), ld(q + x * 8)), avg(ld(p + x * 8 + NP * 4), ld(q + x * 8 + NP * 4))), lim); if (zero(c)) continue;
        int m = J->W - x; int16_t *D = d + x * 4; if (m < NP) { memcpy(tmp, D, m * 8); D = tmp; }
        if (mode == 4 || (mode == 0 && unita && !tt && covered(c))) st(D, c);
        else if (mode == 0) { V al = alpha(c); if (!unita) al = mul(al, Vk); V f = unit(al); V rgb = mul(c, f); if (tt) rgb = mul(rgb, T); V b0 = ld(D); st(D, add(rgb, sub(b0, mul(b0, f)))); }
        else { V b0 = ld(D); st(D, vmin(add(c, sub(b0, mul(b0, unit(alpha(c))))), lim)); }
        if (m < NP) memcpy(d + x * 4, tmp, m * 8); } }
    else { if (x1 > J->W) x1 = J->W; edge_row(mode, a, tone, (float)o->f[0], (float)o->f[1], mode == 2 ? 0 : (const float *)o->p + (size_t)yy * J->W, p, q, d, x0, x1, ss); }
  }
  for (int i = 0; i < y1 - y0; i++) if (l->hi[i] >= 0) memset(l->ss + (size_t)i * pt + l->lo[i] / NP * NP * 4, 0, (size_t)(l->hi[i] - l->lo[i] + NP * 2) * 8); }

/* 15 bit fractions of 16.16 positions, four times per sample */
#if defined(__AVX2__)
INL V frac(Pos p) { const V sp = _mm256_setr_epi8(0, 1, 0, 1, 0, 1, 0, 1, 8, 9, 8, 9, 8, 9, 8, 9, 0, 1, 0, 1, 0, 1, 0, 1, 8, 9, 8, 9, 8, 9, 8, 9); return _mm256_shuffle_epi8(_mm256_cvtepu32_epi64(_mm_srli_epi32(_mm_and_si128(p, _mm_set1_epi32(0xFFFF)), 1)), sp); }
INL void places(Pos u, Pos v, int w, int32_t *i) { _mm_storeu_si128((__m128i *)i, _mm_add_epi32(_mm_mullo_epi32(_mm_srai_epi32(v, 16), _mm_set1_epi32(w)), _mm_srai_epi32(u, 16))); }
#elif defined(__ARM_NEON)
INL V frac(Pos p) { const int16x4_t f = vreinterpret_s16_s32(vshr_n_s32(vand_s32(p, vdup_n_s32(0xFFFF)), 1)); return vcombine_s16(vdup_lane_s16(f, 0), vdup_lane_s16(f, 2)); }
INL void places(Pos u, Pos v, int w, int32_t *i) { vst1_s32(i, vmla_n_s32(vshr_n_s32(u, 16), vshr_n_s32(v, 16), w)); }
#else
INL V frac(Pos p) { int16_t w[8]; for (int k = 0; k < 2; k++) for (int c = 0; c < 4; c++) w[k * 4 + c] = (int16_t)((p.p[k] & 0xFFFF) >> 1); return ld(w); }
INL void places(Pos u, Pos v, int w, int32_t *i) { for (int k = 0; k < 2; k++) i[k] = (v.p[k] >> 16) * w + (u.p[k] >> 16); }
#endif
static void inside(double a, double b, double *lo, double *hi);
/* particles (soft_dots) in 16 bit numbers. Textures: 1.0 = ONE, not premultiplied, with a border of one repeated point. Parameters of a particle as in soft_quads.
   sheet 0: directly into the picture; otherwise on black with alpha 1, then 1: added to the picture, 2: picture * alpha + colour */
INL void dot_blend(int16_t *D, V c, int addb, V lim, V solid, int m) { int16_t tmp[NP * 4], *to = D; const V f = unit(alpha(c)); if (m < NP) { memset(tmp, 0, sizeof tmp); memcpy(tmp, D, (size_t)m * 8); D = tmp; }
  const V d = ld(D); st(D, vmax(addb ? vmin(add(d, mul(c, f)), lim) : add(d, mul(sub(c, d), f)), solid)); if (m < NP) memcpy(to, tmp, (size_t)m * 8); }
#define EXACT 64      /* a new exact start of the texture positions every 64 points */
static void dots_band(const Order *o, Local *l, int16_t *fr, int W, int y0, int y1) {
  const double *q = (const double *)o->tri; const int16_t *const *tex = (const int16_t *const *)o->run; const int n = o->i[0], sheet = o->i[1], pt = (W * 2 + 16) * 4; const V lim = set(ONE), solid = sheet ? set(0) : set4(0, 0, 0, ONE); int hit = 0, kept = 0;
  int16_t *buf = sheet ? l->ss : fr, *R[2] = {l->ss + (size_t)pt * BAND, l->ss + (size_t)pt * (BAND + 1)};
  for (int i = 0; i < n; i++, q += 23) { const int ya = q[0] > y0 ? (int)q[0] : y0, yb = q[1] < y1 ? (int)q[1] : y1; if (ya >= yb) continue;
    if (sheet && !hit) { const V e = set4(0, 0, 0, ONE); for (int x = 0; x < W * (y1 - y0); x += NP) st(buf + (size_t)x * 4, e); } hit = 1;
    const double *M = q + 6, *U = q + 12, ux = M[0], vx = M[3]; const int w = (int)q[4] + 2, addb = q[22] != 0, upright_ = M[1] == 0 && vx == 0; const int16_t *t = tex[i]; const int32_t mu = ((int)q[4] + 1) * 65536 - 1, mv = ((int)q[5] + 1) * 65536 - 1, du = (int32_t)lrint(ux * 65536), dv = (int32_t)lrint(vx * 65536);
    const V col = set4(k15(q[18] * 255), k15(q[19] * 255), k15(q[20] * 255), k15(q[21] * 255)); const Pos su = pos(0, du), sv = pos(0, dv); int have[2] = {-1, -1}, xa0 = -1, xb0 = -1, from[2] = {0, 0}, to[2] = {0, 0};
    for (int y = ya; y < yb; y++) { double lo = q[2], hi = q[3]; inside(U[0], U[1] * y + U[2], &lo, &hi); inside(U[3], U[4] * y + U[5], &lo, &hi); const int xa = (int)ceil(lo), xb = (int)ceil(hi); if (xa >= xb) continue;
      const double u0 = M[1] * y + M[2] + 1, v0 = M[4] * y + M[5] + 1; int16_t *row = buf + (size_t)(y - y0) * W * 4;
      if (upright_) {      /* texture rows parallel to the picture rows: the two rows a picture row lies between are stretched to its width once and kept */
        if (xa != xa0 || xb != xb0) { have[0] = have[1] = -1; xa0 = xa; xb0 = xb; }
        double v = v0 < 0 ? 0 : v0 > mv / 65536.0 ? mv / 65536.0 : v0; const int r0 = (int)v; const V fy = set(k15(v - r0));
        if (have[1] == r0 || have[0] == r0 + 1) { int16_t *z = R[0]; R[0] = R[1]; R[1] = z; int k = have[0]; have[0] = have[1]; have[1] = k; k = from[0]; from[0] = from[1]; from[1] = k; k = to[0]; to[0] = to[1]; to[1] = k; }
        const int len = xb - xa;
        for (int k = 0; k < 2; k++) { if (have[k] == r0 + k) continue; have[k] = r0 + k; kept = 1; int16_t *r = R[k]; const int16_t *src = t + (size_t)(r0 + k) * w * 4; const Pos none = pos(0, 0); int f = len, e = 0;
          for (int s0 = 0; s0 < len; s0 += EXACT) { Pos uu = at((int32_t)floor((u0 + ux * (xa + s0)) * 65536), su);
            for (int x = s0; x < s0 + EXACT && x < len; x += NP, uu = next(uu, du)) { const Pos a = within(uu, mu); int32_t ix[NP]; V L, H; places(a, none, 0, ix); pairs(src, ix, &L, &H); const V c = mul(add(L, mul(sub(H, L), frac(a))), col); st(r + (size_t)x * 4, c); if (!zero(alpha(c))) { if (x < f) f = x; e = x + NP; } } }
          from[k] = f; to[k] = e; }
        const int f = from[0] < from[1] ? from[0] : from[1], e0 = to[0] > to[1] ? to[0] : to[1], e = e0 < len ? e0 : len; const int16_t *A = R[0], *B = R[1]; int16_t *D = row + (size_t)xa * 4; int x = f;      /* what is transparent on the left and right is left out */
        for (; x + NP <= e; x += NP) { const V a = ld(A + (size_t)x * 4); dot_blend(D + (size_t)x * 4, add(a, mul(sub(ld(B + (size_t)x * 4), a), fy)), addb, lim, solid, NP); }
        if (x < e) { const V a = ld(A + (size_t)x * 4); dot_blend(D + (size_t)x * 4, add(a, mul(sub(ld(B + (size_t)x * 4), a), fy)), addb, lim, solid, e - x); }
        continue; }
      for (int s0 = xa; s0 < xb; s0 += EXACT) { const int e = s0 + EXACT < xb ? s0 + EXACT : xb; Pos uu = at((int32_t)floor((u0 + ux * s0) * 65536), su), vv = at((int32_t)floor((v0 + vx * s0) * 65536), sv);
        for (int x = s0; x < e; x += NP, uu = next(uu, du), vv = next(vv, dv)) { const Pos a = within(uu, mu), b = within(vv, mv); int32_t ix[NP]; V L, H, L2, H2; places(a, b, w, ix); pairs(t, ix, &L, &H); pairs(t + w * 4, ix, &L2, &H2);
          const V fx = frac(a), p = add(L, mul(sub(H, L), fx)), p2 = add(L2, mul(sub(H2, L2), fx)); dot_blend(row + (size_t)x * 4, mul(add(p, mul(sub(p2, p), frac(b))), col), addb, lim, solid, e - x); } } } }
  if (kept) memset(l->ss + (size_t)pt * BAND, 0, (size_t)pt * 2 * 2);
  if (!hit || !sheet) return; const int N = W * (y1 - y0);
  for (int x = 0; x < N; x += NP) { int16_t tmp[NP * 4], *D = fr + (size_t)x * 4; const int m = N - x; if (m < NP) { memset(tmp, 0, sizeof tmp); memcpy(tmp, D, (size_t)m * 8); D = tmp; }
    const V s = ld(buf + (size_t)x * 4), d = ld(D); st(D, vmax(vmin(add(sheet == 2 ? mul(d, unit(alpha(s))) : d, s), lim), set4(0, 0, 0, ONE))); if (m < NP) memcpy(fr + (size_t)x * 4, tmp, (size_t)m * 8); }
  memset(buf, 0, (size_t)(N + NP) * 8); }

/* ---- one strip of the picture ---- */
/* Pixel program of the game (shader_soft.py): registers of 64 points; an input below 0 is a constant (-1 ...), a value per column (-1025 ...) or per row (-2049 ...).
   op 40 = texture anywhere, 41 = texture whose position depends only on column and row (the two texture rows are mixed first, then only along the row). 
   op 42 = number from a list, by a whole number: noise that was calculated once per cell (columns.rs). Results are limited to 0..1 and blended with 32 bit numbers. */
typedef struct { const int32_t *code; int32_t n, regs, nconst, ncol, nrow, nsep, x0, x1, y0, y1, sf, df, based, out[4]; float base[3]; const float *consts, *col, *row; const uint8_t *tex[8]; int32_t tw[8], th[8], wrap[8]; const void *sep[16][6]; const float *list[8]; int32_t from[8], len[8]; const int32_t *less; int32_t nless, row0, colours, outless[4]; const float *parts; int nparts; float first, each; const float *rowp; } Prog;
#define NB 128      /* the planners (shader_soft.py, program.rs) give columns for at least one block */
#if defined(__clang__)
#define IVDEP _Pragma("clang loop vectorize(assume_safety)")
#else
#define IVDEP _Pragma("GCC ivdep")
#endif
#define EACH IVDEP for (int i = 0; i < NB; i++)      /* target and source are the same register or do not touch at all */
#define BITS(x) (*(const U1 *)&(x))
typedef uint32_t __attribute__((may_alias)) U1;
typedef float G4 __attribute__((vector_size(16))); typedef uint8_t C4 __attribute__((vector_size(4)));
static inline G4 tx4(const uint8_t *t) { C4 b; memcpy(&b, t, 4); return __builtin_convertvector(b, G4); }
/* sine in short loops that every compiler turns into vector instructions; calculated in double, so the rounded result is as good as sinf (noise of the game multiplies it by large numbers). add = pi / 2: cosine */
static void sines(const float *a, float *d, double add) { const double K = 6755399441055744.0;      /* adding and subtracting this number rounds to a whole one */
  IVDEP for (int i = 0; i < NB; i++) { double x = (double)a[i] + add, n = (x * 0.31830988618379067154 + K) - K, h = (n * 0.5 + K) - K, sg = n - 2 * h, r = (x - n * 3.14159265358979311600) - n * 1.2246467991473532e-16, q = r * r; sg = 1 - 2 * sg * sg;
    double p = -7.6471637318198164759e-13 + q * 2.8114572543455207632e-15; p = 1.6059043836821614599e-10 + q * p; p = -2.5052108385441718775e-08 + q * p; p = 2.7557319223985890653e-06 + q * p; p = -1.9841269841269841270e-04 + q * p; p = 8.3333333333333333333e-03 + q * p; p = -1.6666666666666666667e-01 + q * p;
    d[i] = (float)(sg * (r + r * q * p)); } }
/* 2^x and log2(x), four at a time in double, so that the rounded result is as good as exp2f and log2f. The C library of Windows needs 140 and 50 clocks per number for them (measured), and every power in a program of the game is one of each */
typedef double D4 __attribute__((vector_size(32))); typedef int64_t I4 __attribute__((vector_size(32))); typedef float S4 __attribute__((vector_size(16))); typedef int32_t N4 __attribute__((vector_size(16)));
#define ALL(x) {x, x, x, x}
#define PICK(m, x, y) (((x) & (m)) | ((y) & ~(m)))
static void powers(const float *a, float *d) { const D4 K = ALL(6755399441055744.0), lo = ALL(-151.0), hi = ALL(129.0), ln = ALL(0.69314718055994530942); const D4 c2 = ALL(1. / 2), c3 = ALL(1. / 6), c4 = ALL(1. / 24), c5 = ALL(1. / 120), c6 = ALL(1. / 720), c7 = ALL(1. / 5040), c8 = ALL(1. / 40320), one = ALL(1.0); const I4 bias = ALL(1023);
  for (int i = 0; i < NB; i += 4) { S4 q; memcpy(&q, a + i, 16); D4 x = __builtin_convertvector(q, D4); I4 m = (I4)(x < lo); x = (D4)PICK(m, (I4)lo, (I4)x); m = (I4)(x > hi); x = (D4)PICK(m, (I4)hi, (I4)x);      /* beyond: 0 and infinite; not a number stays that */
    const D4 k = x + K, r = (x - (k - K)) * ln; const D4 p = one + r * (one + r * (c2 + r * (c3 + r * (c4 + r * (c5 + r * (c6 + r * (c7 + r * c8))))))); q = __builtin_convertvector(p * (D4)(((I4)k + bias) << 52), S4); memcpy(d + i, &q, 16); } }
static void logs(const float *a, float *d) { typedef uint64_t L4 __attribute__((vector_size(32))); const D4 big = ALL(4503599627370496.0), one = ALL(1.0), k = ALL(2.8853900817779268147), c3 = ALL(1. / 3), c5 = ALL(1. / 5), c7 = ALL(1. / 7), c9 = ALL(1. / 9), off = ALL(4503599627370496.0 + 1024); const L4 half = ALL(0x3FE6A09E667F3BCDull), up = ALL(1024ull << 52); const S4 zero = ALL(0.f), top = ALL(__FLT_MAX__); const N4 low = ALL((int32_t)0xFF800000), none = ALL(0x7FC00000);
  for (int i = 0; i < NB; i += 4) { S4 q; memcpy(&q, a + i, 16); const D4 x = __builtin_convertvector(q, D4); const L4 e = ((L4)x - half + up) >> 52; const D4 m = (D4)((L4)x - (e << 52) + up), n = (D4)(e | (L4)big) - off, s = (m - one) / (m + one), z = s * s;      /* m between sqrt(1/2) and sqrt(2) */
    N4 o = (N4)__builtin_convertvector(n + k * s * (one + z * (c3 + z * (c5 + z * (c7 + z * c9)))), S4); N4 w = (N4)(q == zero); o = PICK(w, low, o); w = (N4)(q < zero) | (N4)(q != q); o = PICK(w, none, o); w = (N4)(q > top); o = PICK(w, (N4)q, o); memcpy(d + i, &o, 16); } }
#if defined(__AVX2__)
/* d = m[a] + (m[b] - m[a]) * f. Enlarged textures: the 8 points lie between at most 8 neighbouring texels, one load is enough for all of them (m has 8 more numbers at its end) */
static inline void stretch8(const float *m, const int32_t *a, const int32_t *b, const float *f, float *d) {
  for (int i = 0; i < NB; i += 8) { const __m256i A = _mm256_loadu_si256((const __m256i *)(a + i)), B = _mm256_loadu_si256((const __m256i *)(b + i)); const int from = a[i] < a[i + 7] ? a[i] : a[i + 7]; const __m256i o = _mm256_set1_epi32(from), p = _mm256_sub_epi32(A, o), q = _mm256_sub_epi32(B, o); __m256 l, r;
    if (_mm256_testz_si256(_mm256_or_si256(p, q), _mm256_set1_epi32(~7))) { const __m256 v = _mm256_loadu_ps(m + from); l = _mm256_permutevar8x32_ps(v, p); r = _mm256_permutevar8x32_ps(v, q); }
    else { const int32_t *x = a + i, *y = b + i; l = _mm256_setr_ps(m[x[0]], m[x[1]], m[x[2]], m[x[3]], m[x[4]], m[x[5]], m[x[6]], m[x[7]]); r = _mm256_setr_ps(m[y[0]], m[y[1]], m[y[2]], m[y[3]], m[y[4]], m[y[5]], m[y[6]], m[y[7]]); }
    _mm256_storeu_ps(d + i, _mm256_add_ps(l, _mm256_mul_ps(_mm256_sub_ps(r, l), _mm256_loadu_ps(f + i)))); } }
/* a position that is infinite or not a number becomes 0 */
#define SOLID(q) _mm256_and_ps(q, _mm256_cmp_ps(_mm256_sub_ps(q, q), _mm256_setzero_ps(), _CMP_EQ_OQ))
/* texture at any position, 8 points at once, only the colours that are needed */
static void texture8(const uint8_t *t, int w, int h, int rep, const float *a, const float *b, float *const *out) {
  const __m256 W = _mm256_set1_ps((float)w), H = _mm256_set1_ps((float)h), half = _mm256_set1_ps(.5f), one = _mm256_set1_ps(1.f), k = _mm256_set1_ps(1 / 255.f); const __m256i w1 = _mm256_set1_epi32(w - 1), h1 = _mm256_set1_epi32(h - 1), z = _mm256_setzero_si256(), i1 = _mm256_set1_epi32(1), ff = _mm256_set1_epi32(255), wi = _mm256_set1_epi32(w);
  for (int i = 0; i < NB; i += 8) { __m256 u = _mm256_sub_ps(_mm256_mul_ps(_mm256_loadu_ps(a + i), W), half), v = _mm256_sub_ps(_mm256_mul_ps(_mm256_sub_ps(one, _mm256_loadu_ps(b + i)), H), half); u = SOLID(u); v = SOLID(v); __m256 fu = _mm256_floor_ps(u), fv = _mm256_floor_ps(v);
    __m256i x0 = _mm256_cvttps_epi32(fu), y0 = _mm256_cvttps_epi32(fv), x1 = _mm256_add_epi32(x0, i1), y1 = _mm256_add_epi32(y0, i1); const __m256 du = fu, dv = fv; fu = _mm256_sub_ps(u, fu); fv = _mm256_sub_ps(v, fv);
    if (rep && ((w & (w - 1)) || (h & (h - 1)))) {      /* any size: position minus whole textures */
#define ROUND(q, S, n, k) { __m256 g = _mm256_sub_ps(q, _mm256_mul_ps(S, _mm256_floor_ps(_mm256_div_ps(q, S)))); __m256i j = _mm256_cvttps_epi32(g); j = _mm256_add_epi32(j, _mm256_and_si256(_mm256_cmpgt_epi32(z, j), _mm256_set1_epi32(n))); k##0 = _mm256_andnot_si256(_mm256_cmpgt_epi32(j, k##w), j); j = _mm256_add_epi32(k##0, i1); k##1 = _mm256_andnot_si256(_mm256_cmpgt_epi32(j, k##w), j); }
      const __m256i xw = w1, yw = h1; ROUND(du, W, w, x) ROUND(dv, H, h, y) }
#undef ROUND
    else if (rep) { x0 = _mm256_and_si256(x0, w1); x1 = _mm256_and_si256(x1, w1); y0 = _mm256_and_si256(y0, h1); y1 = _mm256_and_si256(y1, h1); }      /* sizes are powers of two */
    else { x0 = _mm256_min_epi32(_mm256_max_epi32(x0, z), w1); x1 = _mm256_min_epi32(_mm256_max_epi32(x1, z), w1); y0 = _mm256_min_epi32(_mm256_max_epi32(y0, z), h1); y1 = _mm256_min_epi32(_mm256_max_epi32(y1, z), h1); }
    y0 = _mm256_mullo_epi32(y0, wi); y1 = _mm256_mullo_epi32(y1, wi); int32_t o[4][8]; _mm256_storeu_si256((__m256i *)o[0], _mm256_add_epi32(y0, x0)); _mm256_storeu_si256((__m256i *)o[1], _mm256_add_epi32(y0, x1)); _mm256_storeu_si256((__m256i *)o[2], _mm256_add_epi32(y1, x0)); _mm256_storeu_si256((__m256i *)o[3], _mm256_add_epi32(y1, x1));
    const int32_t *T = (const int32_t *)t; __m256i p[4];
    if (_mm256_movemask_epi8(_mm256_cmpeq_epi32(_mm256_sub_epi32(x1, x0), i1)) == -1) for (int c = 0; c < 4; c += 2) { const int32_t *q = o[c];      /* two neighbours with one load */
#define TWO(i, j) _mm_castsi128_ps(_mm_unpacklo_epi64(_mm_loadl_epi64((const __m128i *)(T + q[i])), _mm_loadl_epi64((const __m128i *)(T + q[j]))))
      const __m256 l = _mm256_insertf128_ps(_mm256_castps128_ps256(TWO(0, 1)), TWO(4, 5), 1), r = _mm256_insertf128_ps(_mm256_castps128_ps256(TWO(2, 3)), TWO(6, 7), 1); p[c] = _mm256_castps_si256(_mm256_shuffle_ps(l, r, 0x88)); p[c + 1] = _mm256_castps_si256(_mm256_shuffle_ps(l, r, 0xDD)); }
#undef TWO
    else for (int c = 0; c < 4; c++) { const int32_t *q = o[c]; p[c] = _mm256_setr_epi32(T[q[0]], T[q[1]], T[q[2]], T[q[3]], T[q[4]], T[q[5]], T[q[6]], T[q[7]]); }
    for (int c = 0; c < 4; c++) if (out[c]) { const __m128i sh = _mm_cvtsi32_si128(c * 8);
#define C8(j) _mm256_cvtepi32_ps(_mm256_and_si256(_mm256_srl_epi32(p[j], sh), ff))
      __m256 A = C8(0), B = C8(1), C = C8(2), D = C8(3); A = _mm256_add_ps(A, _mm256_mul_ps(_mm256_sub_ps(B, A), fu)); C = _mm256_add_ps(C, _mm256_mul_ps(_mm256_sub_ps(D, C), fu)); _mm256_storeu_ps(out[c] + i, _mm256_mul_ps(_mm256_add_ps(A, _mm256_mul_ps(_mm256_sub_ps(C, A), fv)), k)); } } }
#undef C8
#endif
/* blending with the picture: f, h = factors of source and picture (Unity numbers), one loop per factor instead of one decision per point */
static void blend_block(const Prog *g, const float *const *o, int16_t *D, int m) {
#if defined(__AVX2__)
  if (!g->based && (g->sf == 1 || g->sf == 5) && (g->df == 1 || g->df == 10)) {      /* the usual factors: colour (times opacity) onto the picture, or onto picture * (1 - opacity), in 16 bit numbers */
    const __m256 one = _mm256_set1_ps(1), zf = _mm256_setzero_ps(), k = _mm256_set1_ps(ONE); const V lim = set(ONE), rgb = set4(-1, -1, -1, 0); const __m256i st8 = _mm256_setr_epi32(0, 1, 2, 3, 4, 5, 6, 7);
    for (int i = 0; i < m; i += 8) { const int n = m - i; const __m256i use = n >= 8 ? _mm256_set1_epi32(-1) : _mm256_cmpgt_epi32(_mm256_set1_epi32(n), st8); __m256i e[4]; const __m256 al = _mm256_min_ps(_mm256_max_ps(_mm256_maskload_ps(o[3] + i, use), zf), one), w = g->sf == 5 ? _mm256_mul_ps(al, k) : k;
      for (int c = 0; c < 3; c++) e[c] = _mm256_cvtps_epi32(_mm256_mul_ps(_mm256_min_ps(_mm256_max_ps(_mm256_maskload_ps(o[c] + i, use), zf), one), w)); e[3] = _mm256_cvtps_epi32(_mm256_mul_ps(al, k));
      if (g->df == 1) { const __m256i z = _mm256_or_si256(_mm256_or_si256(e[0], e[1]), e[2]); if (_mm256_testz_si256(z, z)) continue; }      /* nothing is added here (between the drops of the rain) */
      const __m256i rg = _mm256_or_si256(e[0], _mm256_slli_epi32(e[1], 16)), ba = _mm256_or_si256(e[2], _mm256_slli_epi32(e[3], 16)), l = _mm256_unpacklo_epi32(rg, ba), h = _mm256_unpackhi_epi32(rg, ba); V S[2] = {_mm256_permute2x128_si256(l, h, 0x20), _mm256_permute2x128_si256(l, h, 0x31)};
      for (int j = 0; j < 2 && n > j * 4; j++) { int16_t tmp[NP * 4], *to = D + (size_t)(i + j * 4) * 4, *p = to; const int left = n - j * 4; if (left < 4) { memset(tmp, 0, sizeof tmp); memcpy(tmp, to, (size_t)left * 8); p = tmp; }
        const V d = ld(p), c = and_(S[j], rgb); st(p, vmin(add(c, g->df == 1 ? d : sub(d, and_(mul(d, unit(alpha(S[j]))), rgb))), lim)); if (left < 4) memcpy(to, tmp, (size_t)left * 8); } }
    return; }
#if !defined(__clang__)      /* clang builds a faster loop from the plain one below */
  {      /* every other pair of factors, 8 points at once */
    const __m256 one = _mm256_set1_ps(1), zf = _mm256_setzero_ps(), k = _mm256_set1_ps(ONE), ik = _mm256_set1_ps(1.f / ONE), hf = _mm256_set1_ps(.5f); const __m256i st8 = _mm256_setr_epi32(0, 1, 2, 3, 4, 5, 6, 7), full = _mm256_set1_epi32(ONE);
    for (int i = 0; i < m; i += 8) { const int n = m - i; int16_t tmp[32], *to = D + (size_t)i * 4, *p = to; if (n < 8) { memset(tmp, 0, sizeof tmp); memcpy(tmp, to, (size_t)n * 8); p = tmp; } const __m256i use = n >= 8 ? _mm256_set1_epi32(-1) : _mm256_cmpgt_epi32(_mm256_set1_epi32(n), st8), A = _mm256_loadu_si256((const __m256i *)p), B = _mm256_loadu_si256((const __m256i *)(p + 16));
      __m256 s[4]; for (int c = 0; c < 4; c++) s[c] = _mm256_min_ps(_mm256_max_ps(_mm256_maskload_ps(o[c] + i, use), zf), one); __m256i e[4]; e[3] = full;
      for (int c = 0; c < 3; c++) { __m256 z; if (g->based) z = _mm256_set1_ps(g->base[c]); else { const __m256i w = _mm256_setr_epi8(-1, -1, c * 2, c * 2 + 1, -1, -1, c * 2 + 8, c * 2 + 9, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, c * 2, c * 2 + 1, -1, -1, c * 2 + 8, c * 2 + 9, -1, -1, -1, -1, -1, -1, -1, -1); z = _mm256_mul_ps(_mm256_cvtepi32_ps(_mm256_srai_epi32(_mm256_permute4x64_epi64(_mm256_unpacklo_epi64(_mm256_shuffle_epi8(A, w), _mm256_shuffle_epi8(B, w)), 0xD8), 16)), ik); }
        __m256 f[2]; for (int w = 0; w < 2; w++) switch (w ? g->df : g->sf) { case 0: f[w] = zf; break; case 1: f[w] = one; break; case 2: f[w] = z; break; case 3: f[w] = s[c]; break; case 4: f[w] = _mm256_sub_ps(one, z); break; case 5: f[w] = s[3]; break; case 6: f[w] = _mm256_sub_ps(one, s[c]); break; default: f[w] = _mm256_sub_ps(one, s[3]); }
        const __m256 v = _mm256_min_ps(_mm256_max_ps(_mm256_add_ps(_mm256_mul_ps(s[c], f[0]), _mm256_mul_ps(z, f[1])), zf), one); e[c] = _mm256_cvttps_epi32(_mm256_add_ps(_mm256_mul_ps(v, k), hf)); }
      const __m256i rg = _mm256_or_si256(e[0], _mm256_slli_epi32(e[1], 16)), ba = _mm256_or_si256(e[2], _mm256_slli_epi32(e[3], 16)), l = _mm256_unpacklo_epi32(rg, ba), h = _mm256_unpackhi_epi32(rg, ba); __m256i x = _mm256_permute2x128_si256(l, h, 0x20), y = _mm256_permute2x128_si256(l, h, 0x31);
      if (!g->based) { x = _mm256_blend_epi16(x, A, 0x88); y = _mm256_blend_epi16(y, B, 0x88); } _mm256_storeu_si256((__m256i *)p, x); _mm256_storeu_si256((__m256i *)(p + 16), y); if (n < 8) memcpy(to, tmp, (size_t)n * 8); } }
  return;
#endif
#endif
  float s[4][NB], z[NB], f[NB], h[NB];
  for (int c = 0; c < 4; c++) { const float *q = o[c]; float *d = s[c]; IVDEP for (int i = 0; i < m; i++) { float v = q[i]; v = v < 0 ? 0 : v; d[i] = v > 1 ? 1 : v; } }
  for (int c = 0; c < 3; c++) { if (g->based) for (int i = 0; i < m; i++) z[i] = g->base[c]; else for (int i = 0; i < m; i++) z[i] = D[i * 4 + c] * (1.f / ONE);
    for (int w = 0; w < 2; w++) { float *d = w ? h : f; const float *q = s[c], *a = s[3];
#define FACTOR(E) for (int i = 0; i < m; i++) d[i] = E; break
      switch (w ? g->df : g->sf) { case 0: FACTOR(0); case 1: FACTOR(1); case 2: FACTOR(z[i]); case 3: FACTOR(q[i]); case 4: FACTOR(1 - z[i]); case 5: FACTOR(a[i]); case 6: FACTOR(1 - q[i]); default: FACTOR(1 - a[i]); } }
#undef FACTOR
    int32_t r[NB]; for (int i = 0; i < m; i++) { float v = s[c][i] * f[i] + z[i] * h[i]; v = v < 0 ? 0 : v; v = v > 1 ? 1 : v; r[i] = (int32_t)(v * ONE + 0.5f); } for (int i = 0; i < m; i++) D[i * 4 + c] = (int16_t)r[i]; }
  if (g->based) for (int i = 0; i < m; i++) D[i * 4 + 3] = ONE; }
static void prog_block(const Prog *g, const float *const *in, float (*R)[NB], float *const *mix, const int *lo, int x) {
  for (int k = 0; k < g->n; k++) { const int32_t *q = g->code + k * 9; int op = q[0];
    if (op == 41) { const int32_t *a = (const int32_t *)g->sep[q[2]][0] + x, *b = (const int32_t *)g->sep[q[2]][1] + x; const float *f = (const float *)g->sep[q[2]][2] + x; int l = lo[q[2]], w = g->tw[q[1]];
      for (int c = 0; c < 4; c++) if (q[5 + c] >= 0) { const float *m = mix[q[2]] + (size_t)c * w - l; float *d = R[q[5 + c]];
#if defined(__AVX2__)
        stretch8(m, a, b, f, d);
#else
        EACH { float p = m[a[i]]; d[i] = p + (m[b[i]] - p) * f[i]; }
#endif
      }
      continue; }
#define IN(j) (q[j] >= 0 ? R[q[j]] : in[-1 - q[j]] + (q[j] < -1024 && q[j] >= -2048 ? x : 0))
    const float *a = IN(2), *b = IN(3), *c = IN(4);
    if (op == 40) { int w = g->tw[q[1]], h = g->th[q[1]], rep = g->wrap[q[1]] == 0; const uint8_t *t = g->tex[q[1]];
#if defined(__AVX2__)
      { float *out[4]; for (int n = 0; n < 4; n++) out[n] = q[5 + n] >= 0 ? R[q[5 + n]] : 0; texture8(t, w, h, rep, a, b, out); continue; }
#endif
      const G4 k255 = {1 / 255.f, 1 / 255.f, 1 / 255.f, 1 / 255.f}; float o[NB][4];
      EACH { float u = a[i] * w - 0.5f, v = (1 - b[i]) * h - 0.5f, fu, fv; u = u - u == 0 ? u : 0; v = v - v == 0 ? v : 0; fu = floorf(u); fv = floorf(v); int x0 = (int)fu, y0 = (int)fv, x1 = x0 + 1, y1 = y0 + 1; fu = u - fu; fv = v - fv;
        if (rep) { x0 %= w; x1 %= w; y0 %= h; y1 %= h; if (x0 < 0) x0 += w; if (x1 < 0) x1 += w; if (y0 < 0) y0 += h; if (y1 < 0) y1 += h; }
        else { x0 = x0 < 0 ? 0 : x0 >= w ? w - 1 : x0; x1 = x1 < 0 ? 0 : x1 >= w ? w - 1 : x1; y0 = y0 < 0 ? 0 : y0 >= h ? h - 1 : y0; y1 = y1 < 0 ? 0 : y1 >= h ? h - 1 : y1; }
        const uint8_t *A = t + (size_t)y0 * w * 4, *B = t + (size_t)y1 * w * 4; G4 p = tx4(A + x0 * 4), r = tx4(B + x0 * 4); p += (tx4(A + x1 * 4) - p) * fu; r += (tx4(B + x1 * 4) - r) * fu; p = (p + (r - p) * fv) * k255; memcpy(o[i], &p, 16); }
      for (int n = 0; n < 4; n++) if (q[5 + n] >= 0) { float *d = R[q[5 + n]]; EACH d[i] = o[i][n]; }
      continue; }
    float *d = R[q[5]]; U1 *D = (U1 *)d;
    if (op == 42) { const float *t = g->list[q[1]]; const int from = g->from[q[1]], top = g->len[q[1]] - 1;
#if defined(__AVX2__)
      /* neighbours lie in the same or in the next cells: one load holds the numbers of all 8 points */
      const __m256i lo8 = _mm256_setzero_si256(), hi8 = _mm256_set1_epi32(top), f8 = _mm256_set1_epi32(from), same = _mm256_set1_epi32(~7);
      for (int i = 0; i < NB; i += 8) { const __m256i k = _mm256_min_epi32(_mm256_max_epi32(_mm256_sub_epi32(_mm256_cvttps_epi32(_mm256_loadu_ps(a + i)), f8), lo8), hi8); const int l = _mm256_extract_epi32(k, 0), r = _mm256_extract_epi32(k, 7); int m = l < r ? l : r; m = m > top - 7 ? top - 7 : m; const __m256i n = _mm256_sub_epi32(k, _mm256_set1_epi32(m));
        if (top >= 7 && _mm256_testz_si256(n, same)) _mm256_storeu_ps(d + i, _mm256_permutevar8x32_ps(_mm256_loadu_ps(t + m), n)); else { int32_t j[8]; _mm256_storeu_si256((__m256i *)j, k); for (int c = 0; c < 8; c++) d[i + c] = t[j[c]]; } }      /* no gather: it is slow on processors with the protection against Downfall */
#else
      int32_t j[NB]; EACH { int v = (int)a[i] - from; v = v < 0 ? 0 : v; j[i] = v > top ? top : v; } for (int i = 0; i < NB; i++) d[i] = t[j[i]];
#endif
      continue; }
    switch (op) { case 0: EACH d[i] = a[i] + b[i]; break; case 1: EACH d[i] = a[i] * b[i]; break; case 2: EACH d[i] = a[i] * b[i] + c[i]; break; case 3: EACH d[i] = a[i] / b[i]; break;
      case 4: EACH d[i] = a[i] < b[i] ? a[i] : b[i]; break; case 5: EACH d[i] = a[i] > b[i] ? a[i] : b[i]; break; case 6: EACH d[i] = a[i] - floorf(a[i]); break; case 7: EACH d[i] = sqrtf(a[i]); break; case 8: EACH d[i] = 1 / sqrtf(a[i]); break;
      case 9: powers(a, d); break; case 10: logs(a, d); break; case 11: EACH d[i] = fabsf(a[i]); break; case 12: EACH { float v = a[i] < 0 ? 0 : a[i]; d[i] = v > 1 ? 1 : v; } break;
      case 13: EACH D[i] = a[i] < b[i] ? ~0u : 0; break; case 14: EACH D[i] = a[i] >= b[i] ? ~0u : 0; break; case 15: EACH D[i] = a[i] == b[i] ? ~0u : 0; break; case 16: EACH D[i] = a[i] != b[i] ? ~0u : 0; break;
      case 17: EACH D[i] = BITS(a[i]) & BITS(b[i]); break; case 18: EACH D[i] = BITS(a[i]) | BITS(b[i]); break; case 19: EACH { const uint32_t m = BITS(a[i]) ? ~0u : 0; D[i] = (BITS(b[i]) & m) | (BITS(c[i]) & ~m); } break;
      case 20: EACH d[i] = floorf(a[i]); break; case 21: EACH d[i] = ceilf(a[i]); break; case 22: EACH d[i] = truncf(a[i]); break; case 23: EACH d[i] = rintf(a[i]); break; case 24: sines(a, d, 0); break; case 25: sines(a, d, 1.57079632679489661923); break; default: break; } } }
/* steps with numbers and columns alone, values as they are; x1 = a multiple of NB */
API void soft_values(const Prog *g, int n, const int32_t *out, float *v) { const float *in[2048 + 128]; float R[64][NB]; float (*F)[NB] = (float (*)[NB])malloc(sizeof(float) * NB * (g->nconst + 1)); const int w = g->x1; if (!F) { memset(v, 0, sizeof(float) * (size_t)w * n); return; }
  for (int k = 0; k < g->nconst; k++) { for (int i = 0; i < NB; i++) F[k][i] = g->consts[k]; in[k] = F[k]; } for (int k = 0; k < g->ncol; k++) in[1024 + k] = g->col + (size_t)k * w;
  for (int x = 0; x < w; x += NB) { prog_block(g, in, R, 0, 0, x); for (int k = 0; k < n; k++) memcpy(v + (size_t)k * w + x, R[out[k]], sizeof(float) * NB); }
  free(F); }
/* are the texels of this row that the block needs all 0 in the colours of the mask? */
static int black(const Prog *g, const float *m, int lo, int w, int x) { const int32_t *a = (const int32_t *)g->sep[g->row0][0] + x, *b = (const int32_t *)g->sep[g->row0][1] + x; int l = a[0], h = a[0]; IVDEP for (int i = 0; i < NB; i++) { int p = a[i] < b[i] ? a[i] : b[i], q = a[i] < b[i] ? b[i] : a[i]; l = p < l ? p : l; h = q > h ? q : h; }
  for (int c = 0; c < 4; c++) if (g->colours >> c & 1) { const U1 *t = (const U1 *)(m + (size_t)c * w); uint32_t any = 0; IVDEP for (int i = l - lo; i <= h - lo; i++) any |= t[i]; if (any << 1) return 0; }
  return 1; }
/* Rain: only the parts of a row in which a drop can be, one behind the other as if they were neighbours. parts = starts and ends of (column + row), sorted; C = room for the copies of the columns, pos = place in the row, place in the copy, length of every part */
static void parts_row(const Prog *g, const float **in, float (*R)[NB], float *C, int16_t *d, int n, float row, int *pos) {
  const float *col[128]; for (int k = 0; k < g->ncol; k++) { col[k] = in[1024 + k]; in[1024 + k] = C + (size_t)k * (n + 2 * NB); }
  int have = 0, np = 0, end = 0; const float to = 1.f / g->each;
  for (int i = 0; i < g->nparts; i++) { float a = (g->parts[i * 2] - row - g->first) * to - 2, b = (g->parts[i * 2 + 1] - row - g->first) * to + 3; if (b <= end) continue; if (a >= n) break; const int x0 = a > end ? (int)a : end, x1 = b < n ? (int)b : n; if (x1 <= x0) continue;
    for (int k = 0; k < g->ncol; k++) memcpy(C + (size_t)k * (n + 2 * NB) + have, col[k] + x0, sizeof(float) * (size_t)(x1 - x0)); if (np && pos[np * 3 - 3] + pos[np * 3 - 1] == x0) pos[np * 3 - 1] += x1 - x0; else { pos[np * 3] = x0; pos[np * 3 + 1] = have; pos[np * 3 + 2] = x1 - x0; np++; } have += x1 - x0; end = x1; }
  for (int k = 0; k < g->ncol; k++) { float *c = C + (size_t)k * (n + 2 * NB); for (int i = have; have && i < have + NB; i++) c[i] = c[have - 1]; }
  for (int x = 0, p = 0; x < have; x += NB) { prog_block(g, in, R, 0, 0, x); const float *o[4]; for (int c = 0; c < 4; c++) { const int q = g->out[c]; o[c] = q >= 0 ? R[q] : in[-1 - q] + (q < -1024 && q >= -2048 ? x : 0); }
    for (; p < np && pos[p * 3 + 1] < x + NB; p++) { int a = pos[p * 3 + 1], e = a + pos[p * 3 + 2]; const int s = a > x ? a : x, t = e < x + NB ? e : x + NB; const float *q[4]; for (int c = 0; c < 4; c++) q[c] = o[c] + (s - x); blend_block(g, q, d + (size_t)(pos[p * 3] + s - a) * 4, t - s); if (e > x + NB) break; } }
  for (int k = 0; k < g->ncol; k++) in[1024 + k] = col[k]; }
static void prog_band(const Prog *g, int16_t *fr, int W, int y0, int y1) {
  int a = y0 > g->y0 ? y0 : g->y0, e = y1 < g->y1 ? y1 : g->y1, n = g->x1 - g->x0, N = n < NB ? NB : n; if (a >= e) return;      /* columns are given for at least one block */
  const float *in[2048 + 128]; static const int from = 2048; float R[64][NB]; float (*F)[NB] = (float (*)[NB])malloc(sizeof(float) * NB * (g->nconst + g->nrow + 1)); float *mix[16], *copies = 0; int lo[16], hi[16]; const uint8_t *st[16]; memset(mix, 0, sizeof mix);
  if (!F) return; Prog less = *g; less.code = g->less; less.n = g->nless; memcpy(less.out, g->outless, sizeof less.out);
  for (int k = 0; k < g->nconst; k++) { for (int i = 0; i < NB; i++) F[k][i] = g->consts[k]; in[k] = F[k]; }
  for (int k = 0; k < g->ncol; k++) in[1024 + k] = g->col + (size_t)k * N;
  for (int k = 0; k < g->nrow; k++) in[from + k] = F[g->nconst + k];
  int need[16] = {0}; int ti[16] = {0};
  for (int k = 0; k < g->n; k++) { const int32_t *q = g->code + k * 9; if (q[0] == 41) { int s = q[2]; ti[s] = q[1]; for (int c = 0; c < 4; c++) if (q[5 + c] >= 0) need[s] |= 1 << c; } }
  for (int s = 0; s < g->nsep; s++) { const int32_t *p = (const int32_t *)g->sep[s][0], *r = (const int32_t *)g->sep[s][1]; int l = p[0], h = p[0]; for (int i = 0; i < N; i++) { if (p[i] < l) l = p[i]; if (r[i] < l) l = r[i]; if (p[i] > h) h = p[i]; if (r[i] > h) h = r[i]; }
    lo[s] = l; hi[s] = h; st[s] = g->tex[ti[s]]; mix[s] = (float *)calloc(4 * (size_t)g->tw[ti[s]] + 16, sizeof(float)); if (!mix[s]) goto end; }
  if (g->nparts >= 0 && !g->nsep) { copies = (float *)malloc(sizeof(float) * (size_t)(g->ncol + 1) * (n + 2 * NB) + sizeof(int) * 3 * (size_t)(g->nparts + 1)); }
  for (int y = a; y < e; y++) { int j = y - g->y0; int16_t *d = fr + ((size_t)(y - y0) * W + g->x0) * 4;
    for (int k = 0; k < g->nrow; k++) { float z = g->row[(size_t)k * (g->y1 - g->y0) + j]; for (int i = 0; i < NB; i++) F[g->nconst + k][i] = z; }
    if (copies) { parts_row(g, in, R, copies, d, n, g->rowp[j], (int *)(copies + (size_t)(g->ncol + 1) * (n + 2 * NB))); continue; }
    for (int s = 0; s < g->nsep; s++) { int w = g->tw[ti[s]], m = hi[s] - lo[s] + 1; const uint8_t *A = st[s] + ((size_t)((const int32_t *)g->sep[s][3])[j] * w + lo[s]) * 4, *B = st[s] + ((size_t)((const int32_t *)g->sep[s][4])[j] * w + lo[s]) * 4; float f = ((const float *)g->sep[s][5])[j] / 255.f, e1 = 1 / 255.f - f;
      for (int c = 0; c < 4; c++) if (need[s] >> c & 1) { float *o = mix[s] + (size_t)c * w; for (int i = 0; i < m; i++) o[i] = (float)A[i * 4 + c] * e1 + (float)B[i * 4 + c] * f; } }
    for (int x = 0; x < n; x += NB) { int m = n - x < NB ? n - x : NB, x1 = x; int16_t *D = d + (size_t)x * 4; if (m < NB && n >= NB) { x1 = n - NB; }      /* the last block starts earlier so that it is full */
      const Prog *now = g; if (g->nless && black(g, mix[g->row0], lo[g->row0], g->tw[ti[g->row0]], x1)) now = &less;      /* nothing of the mask here: only the steps that do not hang on it */
      prog_block(now, in, R, mix, lo, x1); int sh = x - x1; const float *o[4];
      for (int c = 0; c < 4; c++) { int q = now->out[c]; o[c] = (q >= 0 ? R[q] : in[-1 - q] + (q < -1024 && q >= -2048 ? x1 : 0)) + sh; }
#if !defined(__AVX2__)
      if (g->based && g->sf == 5 && g->df == 10 && g->out[3] < 0 && g->consts[-1 - g->out[3]] >= 1) { for (int c = 0; c < 3; c++) { const float *s = o[c]; for (int i = 0; i < m; i++) { float v = s[i]; v = v < 0 ? 0 : v > 1 ? 1 : v; D[i * 4 + c] = (int16_t)(v * ONE + 0.5f); } } for (int i = 0; i < m; i++) D[i * 4 + 3] = ONE; continue; }
#endif
      blend_block(g, o, D, m); } }
end: for (int s = 0; s < 16; s++) free(mix[s]);
  free(copies);
  free(F); }

typedef float F8_ __attribute__((vector_size(32), aligned(4)));
/* premultiplied picture of float numbers over everything; o->q = start and end of what is not empty, per row, or 0 */
static void over_band(const float *S, const int32_t *q, int16_t *fr, int W, int y0, int y1) {      /* S, q: from the first row of the strip on */
  for (int y = y0; y < y1; y++) { int x = q ? q[(y - y0) * 2] : 0; const int e = q ? q[(y - y0) * 2 + 1] : W; const float *s = S + (size_t)(y - y0) * W * 4; int16_t *d = fr + (size_t)(y - y0) * W * 4;
#if defined(__AVX2__)
    const __m256 k = _mm256_set1_ps(ONE), one = _mm256_set1_ps(1.f), half = _mm256_set1_ps(0.5f), zf = _mm256_setzero_ps(), top = _mm256_set1_ps(32767.f);
    for (; x + 4 <= e; x += 4) { const __m256 a = _mm256_loadu_ps(s + x * 4), b = _mm256_loadu_ps(s + x * 4 + 8); const __m256i none = _mm256_castps_si256(_mm256_or_ps(a, b)); if (_mm256_testz_si256(none, none)) continue;
      const __m256i old = _mm256_loadu_si256((const __m256i *)(d + x * 4)); __m256 z[2] = {a, b};
      for (int i = 0; i < 2; i++) { const __m256 f = _mm256_cvtepi32_ps(_mm256_cvtepi16_epi32(i ? _mm256_extracti128_si256(old, 1) : _mm256_castsi256_si128(old))); z[i] = _mm256_add_ps(_mm256_add_ps(_mm256_mul_ps(z[i], k), _mm256_mul_ps(f, _mm256_sub_ps(one, _mm256_permute_ps(z[i], 0xff)))), half); z[i] = _mm256_min_ps(_mm256_max_ps(z[i], zf), top); }
      const __m256i n = _mm256_permute4x64_epi64(_mm256_packs_epi32(_mm256_cvttps_epi32(z[0]), _mm256_cvttps_epi32(z[1])), 0xd8); _mm256_storeu_si256((__m256i *)(d + x * 4), _mm256_blend_epi16(n, old, 0x88)); }
#endif
    for (; x < e; x++) { float a = s[x * 4 + 3]; if (a == 0 && s[x * 4] == 0 && s[x * 4 + 1] == 0 && s[x * 4 + 2] == 0) continue; for (int c = 0; c < 3; c++) { float z = s[x * 4 + c] * ONE + d[x * 4 + c] * (1 - a) + 0.5f; d[x * 4 + c] = (int16_t)(z < 0 ? 0 : z > 32767 ? 32767 : z); } } } }
API void soft_quads(float *out, int W, int b0, int b1, int mode, float clear, int n, const double *par, const uint8_t *const *tex);
/* premultiplied piece of float numbers, every point times one colour, over the picture */
static void tinted_band(const Order *o, Local *l, int16_t *fr, int W, int y0, int y1) { const int px = o->i[0], py = o->i[1], w = o->i[2], h = o->i[3], a = y0 > py ? y0 : py, e = y1 < py + h ? y1 : py + h; float *F = (float *)l->ss; const F8_ m = {(float)o->f[0], (float)o->f[1], (float)o->f[2], (float)o->f[3], (float)o->f[0], (float)o->f[1], (float)o->f[2], (float)o->f[3]}; const int32_t q[2] = {px, px + w};
  for (int y = a; y < e; y++) { const float *s = (const float *)o->p + (size_t)(y - py) * w * 4; float *d = F + (size_t)px * 4; int x = 0;
    for (; x + 2 <= w; x += 2) { F8_ v; memcpy(&v, s + x * 4, 32); v *= m; memcpy(d + x * 4, &v, 32); }
    for (; x < w; x++) for (int c = 0; c < 4; c++) d[x * 4 + c] = s[x * 4 + c] * m[c];
    over_band(F, q, fr + (size_t)(y - y0) * W * 4, W, y, y + 1); }
  if (e > a) memset(F + (size_t)px * 4, 0, (size_t)w * 16); }
/* particles on a sheet of their own (soft_quads), then over the picture; only one strip of the sheet exists at a time */
static void layer_band(const Order *o, Local *l, int16_t *fr, int W, int y0, int y1) { const double *p = (const double *)o->tri; const uint8_t *const *tex = (const uint8_t *const *)o->run; const int n = o->i[0]; int32_t q[BAND * 2]; int k = 0, any = 0;
  for (int i = 0; i < n; i++) if (p[i * 23] < y1 && p[i * 23 + 1] > y0) k++;
  if (!k) return;
  double *P = (double *)malloc((size_t)k * (sizeof(double) * 23 + sizeof(void *))); const uint8_t **T = (const uint8_t **)(P + (size_t)k * 23); float *F = (float *)l->ss; if (!P) return;      /* ss is empty between two orders and large enough */
  for (int y = y0; y < y1; y++) { q[(y - y0) * 2] = W; q[(y - y0) * 2 + 1] = 0; }
  k = 0; for (int i = 0; i < n; i++) { const double *a = p + i * 23; if (!(a[0] < y1 && a[1] > y0)) continue; double *d = P + k * 23; memcpy(d, a, sizeof(double) * 23); T[k++] = tex[i];
    for (int y = y0; y < y1; y++) if (y >= a[0] && y < a[1]) { int32_t *r = q + (y - y0) * 2; if (a[2] < r[0]) r[0] = (int)a[2]; if (a[3] > r[1]) r[1] = (int)a[3]; any = 1; }
    d[0] -= y0; d[1] -= y0; d[8] += d[7] * y0; d[11] += d[10] * y0; d[14] += d[13] * y0; d[17] += d[16] * y0; }
  if (any) { soft_quads(F, W, 0, y1 - y0, o->i[1], (float)o->f[0], k, P, T);
    if (o->i[1]) for (int y = 0; y < y1 - y0; y++) for (int x = q[y * 2]; x < q[y * 2 + 1]; x++) F[((size_t)y * W + x) * 4 + 3] = 0;
    over_band(F, q, fr, W, y0, y1); for (int y = 0; y < y1 - y0; y++) if (q[y * 2] < q[y * 2 + 1]) memset(F + ((size_t)y * W + q[y * 2]) * 4, 0, (size_t)(q[y * 2 + 1] - q[y * 2]) * 16); }
  free(P); }
/* what the drawing costs, for the performance log: processor clocks per kind of order, and per pixel program its clocks, points, number of steps, powers, textures and textures in rows */
#if defined(__x86_64__)
#define NOW() ((int64_t)__builtin_ia32_rdtsc())
#else
#define NOW() 0
#endif
#define KINDS 32
#define PROGS 24
static int64_t COST[KINDS + PROGS * 6]; static const void *PWHO[PROGS];
static void paid(const Order *o, int64_t t) { __atomic_fetch_add(&COST[o->op & (KINDS - 1)], t, __ATOMIC_RELAXED); if (o->op != O_PROG) return; const Prog *g = (const Prog *)o->p;
  for (int i = 0; i < PROGS; i++) { const void *w = __atomic_load_n(&PWHO[i], __ATOMIC_RELAXED); if (!w) { const void *none = 0; if (!__atomic_compare_exchange_n(&PWHO[i], &none, g->code, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED) && none != g->code) continue; int64_t *c = COST + KINDS + i * 6; int64_t n[3] = {0, 0, 0}; for (int k = 0; k < g->n; k++) { const int q = g->code[k * 9]; n[0] += q == 9 || q == 10; n[1] += q == 40; n[2] += q == 41; } c[2] = g->n; c[3] = n[0]; c[4] = n[1]; c[5] = n[2]; w = g->code; } if (w == g->code) { __atomic_fetch_add(&COST[KINDS + i * 6], t, __ATOMIC_RELAXED); return; } } }
/* since the last call; o has room for KINDS + 6 * PROGS numbers */
API int soft_costs(int64_t *o) { for (int i = 0; i < KINDS + PROGS * 6; i++) o[i] = __atomic_exchange_n(&COST[i], 0, __ATOMIC_RELAXED); for (int i = 0; i < PROGS; i++) __atomic_store_n(&PWHO[i], (const void *)0, __ATOMIC_RELAXED); return KINDS + PROGS * 6; }
#if defined(SOFT_TIMES)      /* only for measuring: processor clocks per kind of order (0 = output) */
#include <stdio.h>
static uint64_t TK[24], NK[24]; static void tell(void) { static const char *n[] = {"output", "bg", "mixbg", "float", "full", "sprite", "cover", "rows", "cols", "over", "gray", "clamp", "zoom", "shift", "patch", "program", "dots", "layer", "tinted"}; uint64_t a = 1; for (int i = 0; i < 19; i++) a += TK[i]; for (int i = 0; i < 19; i++) if (TK[i]) fprintf(stderr, "  %-8s %5.1f %%  %8.2f M clocks\n", n[i], 100.0 * TK[i] / a, TK[i] / 1e6); }
#define TICK(k) do { uint64_t z_ = __rdtsc(); __atomic_fetch_add(&TK[k], z_ - t_, __ATOMIC_RELAXED); t_ = z_; } while (0)
#define TSTART uint64_t t_ = __rdtsc(); static int told; if (!__atomic_exchange_n(&told, 1, __ATOMIC_RELAXED)) atexit(tell)
#else
#define TICK(k)
#define TSTART
#endif
static void orders(Job *J, int b, Local *l, int16_t *fr, int from, int to);
/* row y of the picture below the zoom or shift: its strip is drawn now if this thread does not have it yet. Everything stays in the cache; the whole picture need not be written to memory and read again */
static const int16_t *below(Job *J, Local *l, int y) { const int b = y / BAND, z = b % RING; int16_t *f = l->ring + (size_t)z * BAND * J->W * 4;
  if (l->have[z] != b) { orders(J, b, l, f, 0, J->lens); l->have[z] = b; } return f + (size_t)(y % BAND) * J->W * 4; }
static void orders(Job *J, int b, Local *l, int16_t *fr, int from, int to) {
  TSTART;
  int W = J->W, y0 = b * BAND, y1 = y0 + BAND < J->H ? y0 + BAND : J->H, n = (y1 - y0) * W;
  for (int k = from; k < to; k++) { Order *o = &J->o[k]; const int64_t since = NOW();
    switch (o->op) {
    case O_BG: { const uint8_t *s = (const uint8_t *)o->p + (size_t)y0 * W * 4; int x = 0; for (; x + NP <= n; x += NP) st(fr + x * 4, from8(s + x * 4)); for (; x < n; x++) for (int c = 0; c < 4; c++) fr[x * 4 + c] = s[x * 4 + c] * 64; break; }
    case O_PROG: prog_band((const Prog *)o->p, fr, W, y0, y1); break;
    case O_DOTS: dots_band(o, l, fr, W, y0, y1); break;
    case O_MIXBG: { const uint8_t *s = (const uint8_t *)o->p + (size_t)y0 * W * 4; V f = set(k15(o->f[0])); int kk = k15(o->f[0]), x = 0;
      for (; x + NP <= n; x += NP) { V a = ld(fr + x * 4); st(fr + x * 4, add(a, mul(sub(from8(s + x * 4), a), f))); }
      for (; x < n; x++) for (int c = 0; c < 4; c++) fr[x * 4 + c] += (int16_t)(((s[x * 4 + c] * 64 - fr[x * 4 + c]) * (kk >> 1) + 8192) >> 14); break; }
    case O_FLOAT: { const float *s = (const float *)o->p + (size_t)y0 * W * 3; for (int x = 0; x < n; x++) { for (int c = 0; c < 3; c++) { float z = s[x * 3 + c] * ONE; fr[x * 4 + c] = (int16_t)(z < 0 ? 0 : z > 32000 ? 32000 : z + 0.5f); } fr[x * 4 + 3] = ONE; } break; }
    case O_FULL: if (!J->keep) memcpy(fr, J->full + (size_t)y0 * W * 4, (size_t)n * 8); break;
    case O_SPRITE: sprite_band(J, o, l, fr, b); break;
    case O_COVER: { V c = set4((int)lrint(o->f[0] * ONE), (int)lrint(o->f[1] * ONE), (int)lrint(o->f[2] * ONE), 0), f = set(k15(o->f[3])); int x = 0; int all = o->f[3] >= 0.99999;
      for (; x + NP <= n; x += NP) { V a = ld(fr + x * 4); st(fr + x * 4, all ? c : add(c, sub(a, mul(a, f)))); }
      for (; x < n; x++) for (int q = 0; q < 3; q++) fr[x * 4 + q] = (int16_t)lrint(o->f[q] * ONE + fr[x * 4 + q] * (1 - o->f[3])); break; }
    case O_ROWS: { const float *al = (const float *)o->p; for (int y = y0; y < y1; y++) { float a = al[y]; if (a <= 0) continue; int16_t *d = fr + (size_t)(y - y0) * W * 4; V c = set4((int)lrint(o->f[0] * a * ONE), (int)lrint(o->f[1] * a * ONE), (int)lrint(o->f[2] * a * ONE), 0), f = set(k15(a)); int x = 0;
        for (; x + NP <= W; x += NP) { V z = ld(d + x * 4); st(d + x * 4, add(c, sub(z, mul(z, f)))); }
        for (; x < W; x++) for (int q = 0; q < 3; q++) d[x * 4 + q] = (int16_t)lrint(o->f[q] * a * ONE + d[x * 4 + q] * (1 - a)); } break; }
    case O_COLS: { const float *al = (const float *)o->p; for (int y = y0; y < y1; y++) { int16_t *d = fr + (size_t)(y - y0) * W * 4; for (int x = 0; x < W; x++) { float a = al[x]; for (int q = 0; q < 3; q++) d[x * 4 + q] = (int16_t)(o->f[q] * a * ONE + d[x * 4 + q] * (1 - a) + 0.5f); } } break; }
    case O_OVER: over_band((const float *)o->p + (size_t)y0 * W * 4, o->q ? (const int32_t *)o->q + y0 * 2 : 0, fr, W, y0, y1); break;
    case O_TINTED: tinted_band(o, l, fr, W, y0, y1); break;
    case O_LAYER: layer_band(o, l, fr, W, y0, y1); break;
    case O_GRAY: { float S = (float)o->f[0], fill = (float)o->f[1]; for (int x = 0; x < n; x++) { float r = fr[x * 4] / (float)ONE, g = fr[x * 4 + 1] / (float)ONE, bl = fr[x * 4 + 2] / (float)ONE, L = r * 0.3f + g * 0.6f + bl * 0.1f - 0.04f; if (L < 0) L = 0; float g0 = L + S, g2 = L - S; if (g0 > 1) g0 = 1; if (g2 < 0) g2 = 0;
        fr[x * 4] = (int16_t)((g0 * fill + r * (1 - fill)) * ONE + 0.5f); fr[x * 4 + 1] = (int16_t)((L * fill + g * (1 - fill)) * ONE + 0.5f); fr[x * 4 + 2] = (int16_t)((g2 * fill + bl * (1 - fill)) * ONE + 0.5f); } break; }
    case O_CLAMP: { V m = set(ONE), z = set(0); int x = 0; for (; x + NP <= n; x += NP) st(fr + x * 4, vmax(vmin(ld(fr + x * 4), m), z)); for (; x < n * 1; x++) for (int q = 0; q < 4; q++) if (fr[x * 4 + q] > ONE) fr[x * 4 + q] = ONE; break; }
    case O_ZOOM: case O_SHIFT: { const int16_t *S = J->other; const int zoom = o->op == O_ZOOM, H = J->H; const double zk = zoom ? o->f[0] : 1.0, cy = zoom ? o->f[2] : H / 2.0 - o->f[1];
      const int32_t *IX = o->bin; const int16_t *WX = (const int16_t *)o->run; const int xa = o->x0, xb = o->x1;      /* see soft_op: columns and weights, the same for every row; only the columns xa .. xb of the source are needed */
      const int16_t *RA[BAND], *RB[BAND];      /* the two source rows of every row, or 0 */
      for (int y = y0; y < y1; y++) { double sy = (y - H / 2.0) / zk + cy; int ya = (int)floor(sy), yb = ya + 1; if (zoom) { ya = ya < 0 ? 0 : ya >= H ? H - 1 : ya; yb = yb < 0 ? 0 : yb >= H ? H - 1 : yb; }
        const int16_t **R[2] = {&RA[y - y0], &RB[y - y0]}; const int q[2] = {ya, yb}; for (int i = 0; i < 2; i++) *R[i] = q[i] < 0 || q[i] >= H ? 0 : k == J->lens ? below(J, l, q[i]) : S + (size_t)q[i] * W * 4; }
      int16_t *T = l->ss + 8;      /* one row, already mixed from two rows of the source, with a border point on each side; cleared again at the end */
      for (int y = y0; y < y1; y++) { double sy = (y - H / 2.0) / zk + cy; int iy = (int)floor(sy); V fy = set(k15(sy - iy)); const int16_t *A = RA[y - y0], *B = RB[y - y0]; const int oa = A != 0, ob = B != 0;
        if (oa && ob) for (int x = xa; x < xb; x += NP) { V a = ld(A + x * 4), b_ = ld(B + x * 4); st(T + x * 4, add(a, mul(sub(b_, a), fy))); }
        else for (int x = xa; x < xb; x += NP) { V a = oa ? ld(A + x * 4) : set(0), b_ = ob ? ld(B + x * 4) : set(0); st(T + x * 4, add(a, mul(sub(b_, a), fy))); }
        if (zoom) { memcpy(T - 4, T, 8); memcpy(T + W * 4, T + (W - 1) * 4, 8); memcpy(T + W * 4 + 4, T + (W - 1) * 4, 8); } else { memset(T - 4, 0, 8); memset(T + W * 4, 0, 16); }
        int16_t *d = fr + (size_t)(y - y0) * W * 4; int x = 0; V L, R;
        for (; x + NP <= W; x += NP) { pairs(T, IX + x, &L, &R); st(d + x * 4, add(L, mul(sub(R, L), ld(WX + x * 4)))); }
        if (x < W) { int16_t last[NP * 4]; pairs(T, IX + x, &L, &R); st(last, add(L, mul(sub(R, L), ld(WX + x * 4)))); memcpy(d + x * 4, last, (size_t)(W - x) * 8); } }
      memset(l->ss, 0, (size_t)(W + 8 + NP) * 8); break; }
    case O_PATCH: { int px = o->i[0], py = o->i[1], pw = o->i[2], ph = o->i[3], f = k15(o->f[0]); const int16_t *S = (const int16_t *)o->p; V F = set(f); int all = o->f[0] >= 0.99999;      /* finished premultiplied piece (text box) with opacity f */
      int xa = px < 0 ? 0 : px, xb = px + pw > W ? W : px + pw;
      for (int y = y0 > py ? y0 : py; y < y1 && y < py + ph; y++) { const int16_t *s = S + (size_t)(y - py) * pw * 4 + (size_t)(xa - px) * 4; int16_t *d = fr + (size_t)(y - y0) * W * 4 + (size_t)xa * 4; int n2 = xb - xa, x = 0; int16_t A[NP * 4], B[NP * 4];
        for (; x < n2; x += NP) { int m = n2 - x; const int16_t *sp = s + x * 4; int16_t *dp = d + x * 4; if (m < NP) { memset(A, 0, sizeof A); memcpy(A, sp, m * 8); memcpy(B, dp, m * 8); sp = A; dp = B; }
          V c = ld(sp); if (zero(c)) continue; if (!all) c = mul(c, F); V b0 = ld(dp); st(dp, add(c, sub(b0, mul(b0, unit(alpha(c)))))); if (m < NP) memcpy(d + x * 4, B, m * 8); } } break; }
    default: break; }
    paid(o, NOW() - since); TICK(o->op); } }
static void band(Job *J, int b, Local *l) {
  int W = J->W, y0 = b * BAND, y1 = y0 + BAND < J->H ? y0 + BAND : J->H, n = (y1 - y0) * W; int16_t *fr = J->keep ? J->full + (size_t)y0 * W * 4 : l->row;
  orders(J, b, l, fr, J->lens < 0 ? 0 : J->lens, J->n);
  TSTART;
  if (J->out && J->bgr == 2) { uint8_t *d = J->out + (size_t)y0 * W * 4, *g = d + (size_t)J->H * W * 4;      /* figure page: B G R A limited to the opacity, and the light above it */
    for (int x = 0; x < n; x++) { int v[4]; for (int c = 0; c < 4; c++) { v[c] = (fr[x * 4 + c] + 32) >> 6; v[c] = v[c] < 0 ? 0 : v[c] > 255 ? 255 : v[c]; }
      for (int c = 0; c < 3; c++) { int z = v[2 - c]; d[x * 4 + c] = (uint8_t)(z < v[3] ? z : v[3]); g[x * 4 + c] = (uint8_t)(z > v[3] ? z - v[3] : 0); } d[x * 4 + 3] = (uint8_t)v[3]; g[x * 4 + 3] = 0; } }
  else if (J->out) { { uint8_t *d = J->out + (size_t)y0 * W * 4; int x = 0; for (; x + NP8 <= n; x += NP8) to8(d + x * 4, fr + x * 4, J->bgr);
      for (; x < n; x++) { for (int c = 0; c < 3; c++) { int v = (fr[x * 4 + c] + 32) >> 6; d[x * 4 + (J->bgr ? 2 - c : c)] = (uint8_t)(v < 0 ? 0 : v > 255 ? 255 : v); } d[x * 4 + 3] = 255; } } }
  TICK(0); }

static int prepare(Job *J, int k);
#if defined(_WIN32)
#define rest_a_little() SwitchToThread()
#else
#include <sched.h>
#define rest_a_little() sched_yield()
#endif
static void work(int id) { if (P.each) { for (;;) { const int i = __atomic_fetch_add(&P.next, 1, __ATOMIC_RELAXED); if (i >= P.count) return; P.each(P.what, i); } }
  Job *J = P.job;
  /* first the triangles of all figures, every thread one figure at a time; the strips need all of them */
  if (J->figures) { for (;;) { const int k = __atomic_fetch_add(&J->fnext, 1, __ATOMIC_RELAXED); if (k >= J->n) break; if (J->o[k].op != O_SPRITE) continue; if (!prepare(J, k)) J->o[k].op = 0;      /* not enough memory: this figure is missing */
       __atomic_fetch_add(&J->fdone, 1, __ATOMIC_RELEASE); }
    for (int i = 0; __atomic_load_n(&J->fdone, __ATOMIC_ACQUIRE) < J->figures; i++) {
#if defined(__x86_64__)
      if (i < 200) { __builtin_ia32_pause(); continue; }
#endif
      rest_a_little(); } }
  for (;;) { int b = __atomic_fetch_add(&P.next, J->step, __ATOMIC_RELAXED); if (b >= J->bands) return; for (int e = b + J->step; b < e && b < J->bands; b++) band(J, b, &J->loc[id]); } }
#if defined(_WIN32)
static DWORD WINAPI helper(LPVOID a)
#else
static void *helper(void *a)
#endif
{ int id = (int)(intptr_t)a, seen = 0;
  for (;;) { m_lock(&P.m); while (P.gen == seen) c_wait(&P.go, &P.m); seen = P.gen; const int late = !P.open; if (!late) P.running++; m_unlock(&P.m);
    if (late) continue;      /* everything is given out already, nobody waits for this thread */
    work(id);
    m_lock(&P.m); if (--P.running == 0) c_all(&P.done); m_unlock(&P.m); }
  return 0; }

API int soft_threads(int n) {      /* once per program */
  if (P.started) return P.threads;
  if (n < 1) n = 1;
  if (n > 64) n = 64;
  m_init(&P.m); m_init(&P.tiles); c_init(&P.go); c_init(&P.done); P.threads = n; P.started = 1;
  for (int i = 1; i < n; i++) {
#if defined(_WIN32)
    HANDLE h = CreateThread(0, 0, helper, (LPVOID)(intptr_t)i, 0, 0); if (h) CloseHandle(h); else { P.threads = i; break; }
#else
    pthread_t h; if (pthread_create(&h, 0, helper, (void *)(intptr_t)i)) { P.threads = i; break; } pthread_detach(h);
#endif
  }
  return P.threads; }

/* Helpers join as long as there is work (open). Only those who did are waited for: waking a slow core can take longer than a small piece of work. */
static void all_threads(void) {
  if (P.threads > 1) { m_lock(&P.m); P.open = 1; P.gen++; c_all(&P.go); m_unlock(&P.m); }
  work(0);
  if (P.threads > 1) { m_lock(&P.m); P.open = 0; while (P.running) c_wait(&P.done, &P.m); m_unlock(&P.m); } }
/* f(what, 0) .. f(what, n - 1) on the threads of the drawing, in any order; not while soft_run works */
API void soft_each(int n, void (*f)(void *, int), void *what) { if (n < 2 || P.threads < 2) { for (int i = 0; i < n; i++) f(what, i); return; } P.each = f; P.what = what; P.count = n; P.next = 0; all_threads(); P.each = 0; }

API Job *soft_new(int W, int H) { Job *J = (Job *)calloc(1, sizeof(Job)); if (!J) return 0; J->W = W; J->H = H; J->lens = -1; J->samples = 2; J->bands = (H + BAND - 1) / BAND; J->full = (int16_t *)calloc((size_t)W * H + 16, 8); J->other = (int16_t *)calloc((size_t)W * H + 16, 8);
  for (int i = 0; i < P.threads; i++) { Local *l = &J->loc[i]; l->ss = (int16_t *)calloc((size_t)(W * 2 + 16) * BAND * 2 + 16, 8); l->hid = (uint64_t *)calloc(WORDS(W * 2) * BAND * 2, 8); l->row = (int16_t *)calloc((size_t)W * BAND + 16, 8); l->ring = (int16_t *)calloc((size_t)W * BAND * RING + 16, 8); l->lo = (int *)calloc(BAND * 2, 4); l->hi = (int *)calloc(BAND * 2, 4); if (!l->ss || !l->hid || !l->row || !l->ring || !l->lo || !l->hi) return 0; }
  return J->full && J->other ? J : 0; }
static void clean(Job *J) { for (int k = 0; k < J->n; k++) { Order *o = &J->o[k]; if (o->vt) continue; free(o->tri); free(o->run); free(o->bin); free(o->bstart); } memset(J->o, 0, sizeof(Order) * J->n); J->n = 0; J->figures = 0; J->lens = -1; }
API void soft_free(Job *J) { if (!J) return; clean(J); for (int i = 0; i < 64; i++) { free(J->loc[i].ss); free(J->loc[i].hid); free(J->loc[i].row); free(J->loc[i].ring); free(J->loc[i].lo); free(J->loc[i].hi); } for (int i = 0; i < MAXO; i++) { free(J->room[i].p); free(J->bins[i].p); } free(J->full); free(J->other); free(J); }
API void soft_drop(Job *J) { clean(J); }

/* keep = 1: the working picture stays complete in memory (needed before zoom and shift, or to read it) */
API void soft_run(Job *J, uint8_t *out, int bgr, int keep, const int *clip) {      /* clip: x0, y0, x1, y1 of the part that is needed, or 0 */
  int all = J->bands; J->c0 = 0; J->c1 = J->W; J->b0 = 0;
  if (clip) { J->c0 = clip[0] < 0 ? 0 : clip[0]; J->c1 = clip[2] > J->W ? J->W : clip[2]; J->b0 = clip[1] < 0 ? 0 : clip[1] / BAND; if (clip[3] < J->H) J->bands = (clip[3] + BAND - 1) / BAND; }
  if (J->lens >= 0) { J->c0 = J->o[J->lens].i[0]; J->c1 = J->o[J->lens].i[1]; for (int i = 0; i < P.threads; i++) for (int z = 0; z < RING; z++) J->loc[i].have[z] = -1; }
  J->step = J->lens < 0 || P.threads == 1 ? 1 : J->bands / (P.threads * 3) + 1;      /* neighbouring strips share their source */
  J->out = out; J->bgr = bgr; J->keep = keep; P.job = J; P.next = J->b0; J->fnext = J->fdone = 0;
  all_threads();
  J->bands = all; clean(J); }

API int soft_op(Job *J, int op, const void *p, const double *f, int nf) { if (J->n >= MAXO) return 1; Order *o = &J->o[J->n++]; o->op = op; o->p = p; for (int i = 0; i < nf && i < 12; i++) o->f[i] = f[i];
  if (op == O_ZOOM || op == O_SHIFT) { const int W = J->W, zoom = op == O_ZOOM; if (J->lens != J->n - 1) { int16_t *t = J->full; J->full = J->other; J->other = t; }
    int32_t *ix = (int32_t *)malloc(sizeof(int32_t) * (W + NP)); int16_t *w = (int16_t *)malloc(8 * (size_t)(W + NP)); if (!ix || !w) { free(ix); free(w); J->n--; return 2; }      /* where every column comes from, and the share of its right neighbour */
    const double zk = zoom ? o->f[0] : 1.0, cx = zoom ? o->f[1] : W / 2.0 - o->f[0], step = 1.0 / zk, sx = (0 - W / 2.0) / zk + cx; int lo = W, hi = 0;
    for (int x = 0; x < W + NP; x++) { double q = sx + x * step; int i = (int)(q + 16384.0) - 16384, g = k15(q - i); if (i < -1) { i = -1; g = 0; } if (i > W - 1) { i = W; g = 0; }
      ix[x] = i; for (int c = 0; c < 4; c++) w[x * 4 + c] = (int16_t)g; if (x < W) { lo = i < lo ? i : lo; hi = i + 2 > hi ? i + 2 : hi; } }
    if (zoom && lo > W - 1) lo = W - 1;
    lo = lo < 0 ? 0 : lo; if (zoom && hi < 1) hi = 1; hi = hi > W ? W : hi; if (zoom && hi >= W) lo = lo > W - 1 ? W - 1 : lo;
    o->bin = ix; o->run = (Run *)w; o->x0 = lo / NP * NP; o->x1 = hi; }
  return 0; }
/* zoom or shift of everything collected so far, without soft_run before it: f as in soft_op, c0 .. c1 = columns of the source that are needed. 1 = not possible here (second zoom, picture read before, very small scale) */
API int soft_lens(Job *J, int op, const double *f, int nf, int c0, int c1) { if (J->lens >= 0 || J->n >= MAXO || !J->n || (op == O_ZOOM && f[0] < 0.7)) return 1; for (int k = 0; k < J->n; k++) if (J->o[k].op == O_FULL || J->o[k].op == O_ZOOM || J->o[k].op == O_SHIFT) return 1;
  J->lens = J->n; if (soft_op(J, op, 0, f, nf)) { J->lens = -1; return 2; } J->o[J->lens].i[0] = c0 < 0 ? 0 : c0; J->o[J->lens].i[1] = c1 > J->W ? J->W : c1; return 0; }
/* samples per picture point and direction for the figures that follow: 2, or 1 for a processor that is too slow (a quarter of the samples; edges and fine lines are a little rougher) */
API void soft_samples(Job *J, int n) { J->samples = n == 1 ? 1 : 2; }
API int soft_sheet(Job *J, const float *p, const int32_t *rows) { if (J->n >= MAXO) return 1; Order *o = &J->o[J->n++]; o->op = O_OVER; o->p = p; o->q = rows; return 0; }
API int soft_tinted(Job *J, const float *p, int x, int y, int w, int h, const double *c) { if (x < 0 || y < 0 || w < 1 || h < 1 || x + w > J->W || y + h > J->H || J->n >= MAXO) return 1; Order *o = &J->o[J->n++]; o->op = O_TINTED; o->p = p; o->i[0] = x; o->i[1] = y; o->i[2] = w; o->i[3] = h; for (int k = 0; k < 4; k++) o->f[k] = c[k]; return 0; }
API int soft_layer(Job *J, int n, const double *par, const uint8_t *const *tex, int light, double clear) { if (J->n >= MAXO) return 1; Order *o = &J->o[J->n]; memset(o, 0, sizeof *o); o->tri = (Tri *)malloc(sizeof(double) * 23 * n + 8); o->run = (Run *)malloc(sizeof(void *) * n + 8); if (!o->tri || !o->run) { free(o->tri); free(o->run); memset(o, 0, sizeof *o); return 2; }
  memcpy(o->tri, par, sizeof(double) * 23 * n); memcpy(o->run, tex, sizeof(void *) * n); o->op = O_LAYER; o->i[0] = n; o->i[1] = light; o->f[0] = clear; J->n++; return 0; }
API int soft_patch(Job *J, const int16_t *p, int x, int y, int w, int h, double f, const int32_t *opaque) { if (J->n >= MAXO) return 1; Order *o = &J->o[J->n++]; o->op = O_PATCH; o->p = p; o->i[0] = x; o->i[1] = y; o->i[2] = w; o->i[3] = h; o->f[0] = f; o->q = opaque; return 0; }
/* longest completely opaque part of every row of a piece: start, end */
API void soft_opaque(const int16_t *p, int w, int h, int32_t *out) { for (int y = 0; y < h; y++) { int best = 0, at = 0, s = 0; for (int x = 0; x <= w; x++) if (x == w || p[((size_t)y * w + x) * 4 + 3] < ONE) { if (x - s > best) { best = x - s; at = s; } s = x + 1; } out[y * 2] = at; out[y * 2 + 1] = at + best; } }
API int16_t *soft_full(Job *J) { return J->full; }

/* texture with a border of one repeated point on each side; the caller frees nothing, dst has (w + 2) * (h + 2) * 4 + 16 bytes */
API void soft_texture(const uint8_t *s, int w, int h, uint8_t *d) { size_t pt = (size_t)(w + 2) * 4;
  for (int y = 0; y < h; y++) { uint8_t *q = d + (y + 1) * pt; memcpy(q + 4, s + (size_t)y * w * 4, (size_t)w * 4); memcpy(q, q + 4, 4); memcpy(q + (size_t)(w + 1) * 4, q + (size_t)w * 4, 4); }
  memcpy(d, d + pt, pt); memcpy(d + (h + 1) * pt, d + h * pt, pt); }

/* figure: vt = x y u v per corner, ix = triangles, runs = count, add, r g b a per group; tr = scale, x, y (picture points); page = size the texture positions refer to */
/* Parts that lie across the texture (a third of all samples) would jump to another texture row with every sample. Their tiles are kept a second time with columns and rows exchanged, made when they are needed for the first time. */
#define TILE 64
static void turn(const Order *o, uint8_t *to, uint8_t *has, const double *u, const double *v) {
  const int w = (int)o->tw, h = (int)o->th, nx = (w + TILE - 1) / TILE; int x0 = (int)fmin(u[0], fmin(u[1], u[2])) - 2, x1 = (int)fmax(u[0], fmax(u[1], u[2])) + 3, y0 = (int)fmin(v[0], fmin(v[1], v[2])) - 2, y1 = (int)fmax(v[0], fmax(v[1], v[2])) + 3;
  x0 = x0 < 0 ? 0 : x0 >= w ? w - 1 : x0; x1 = x1 < 0 ? 0 : x1 >= w ? w - 1 : x1; y0 = y0 < 0 ? 0 : y0 >= h ? h - 1 : y0; y1 = y1 < 0 ? 0 : y1 >= h ? h - 1 : y1;
  for (int b = y0 / TILE; b <= y1 / TILE; b++) for (int a = x0 / TILE; a <= x1 / TILE; a++) { if (__atomic_load_n(&has[b * nx + a], __ATOMIC_ACQUIRE)) continue; m_lock(&P.tiles); if (has[b * nx + a]) { m_unlock(&P.tiles); continue; } const int xe = (a + 1) * TILE < w ? (a + 1) * TILE : w, ye = (b + 1) * TILE < h ? (b + 1) * TILE : h;
    for (int y = b * TILE; y < ye; y += 8) for (int x = a * TILE; x < xe; x++) { uint8_t *d = to + ((size_t)x * h + y) * 4; for (int k = y; k < y + 8 && k < ye; k++, d += 4) memcpy(d, (const uint8_t *)o->q + ((size_t)k * w + x) * 4, 4); }
    __atomic_store_n(&has[b * nx + a], 1, __ATOMIC_RELEASE); m_unlock(&P.tiles); } }
/* for the next soft_sprite: turned = memory filled with 0, (w + 2) * (h + 2) * 4 + 64 bytes; has = one byte per tile of 64 x 64 points of the texture with border, 0. Both belong to the texture and stay with it. */
API void soft_turned(Job *J, uint8_t *turned, uint8_t *has) { J->turned = turned; J->has = has; }
/* vt, ix, runs, mask, texture and the memory of soft_turned must stay as they are until soft_run */
API int soft_sprite(Job *J, const float *vt, int nv, const uint32_t *ix, const double *runs, int nr, const double *tr, const uint8_t *tex, int w, int h, double pw, double ph, int mode, double a, double tone, const void *mask, const double *f, int hsv) {
  if (J->n >= MAXO) return 1;
  Order *o = &J->o[J->n]; memset(o, 0, sizeof *o); const int ss = o->ss = J->samples;
  o->op = O_SPRITE; o->p = mask; o->q = tex; o->tw = w + 2; o->th = h + 2; o->i[0] = mode; o->i[1] = (int)lrint(a * 1e6); o->i[2] = (int)lrint(tone * 1e6); o->i[3] = hsv; o->i[4] = w; o->i[5] = h; for (int i = 0; i < 12; i++) o->f[i] = f ? f[i] : 0;
  o->vt = vt; o->nv = nv; o->ix = ix; o->runs = runs; o->nr = nr; for (int i = 0; i < 3; i++) o->tr[i] = tr[i] * ss; o->page[0] = pw; o->page[1] = ph; o->q2 = J->turned; o->has = J->has; J->turned = 0; J->n++; J->figures++; return 0; }
static void *room(Room *r, size_t n) { if (r->n < n) { free(r->p); r->n = 0; r->p = malloc(n + n / 4); if (r->p) r->n = n + n / 4; } return r->p; }
/* The triangles of one figure, ready for the strips. One thread takes one figure. */
static void corners(const float *vt, int nv, const double *tq, double kx, double ky, float *c) { const float s = (float)(tq[0] * 256.0), x = (float)(tq[1] * 256.0 + 0.5), y = (float)(tq[2] * 256.0 + 0.5), u = (float)kx, v = (float)ky;
  for (int i = 0; i < nv; i++) { c[i * 4] = floorf(vt[i * 4] * s + x) * (1.0f / 256); c[i * 4 + 1] = floorf(vt[i * 4 + 1] * s + y) * (1.0f / 256); c[i * 4 + 2] = vt[i * 4 + 2] * u + 0.5f; c[i * 4 + 3] = vt[i * 4 + 3] * v + 0.5f; } }      /* + 1 (border) - 0.5 (middle) */
INL float min3(float a, float b, float c) { a = a < b ? a : b; return a < c ? a : c; }
INL float max3(float a, float b, float c) { a = a > b ? a : b; return a > c ? a : c; }
INL float mag(float a) { return a < 0 ? -a : a; }
static int prepare(Job *J, int k) {
  Order *o = &J->o[k]; const int ss = o->ss, w = o->i[4], h = o->i[5], W2 = J->W * ss, H2 = (J->bands * BAND < J->H ? J->bands * BAND : J->H) * ss; int nt = 0, n = 0; for (int i = 0; i < o->nr; i++) nt += (int)o->runs[i * 6] / 3;
  const size_t sr = sizeof(Run) * (o->nr + 1), sb = sizeof(int) * (J->bands + 2) * 2, sc = sizeof(float) * 4 * (o->nv + 1); uint8_t *m = (uint8_t *)room(&J->room[k], sr + sb + sc + sizeof(Tri) * (nt + 1) + 64); if (!m) return 0;
  o->run = (Run *)m; o->bstart = (int *)(m + sr); int *at = o->bstart + J->bands + 2; float *cs = (float *)(m + sr + sb); o->tri = (Tri *)(m + sr + sb + sc); memset(o->bstart, 0, sb); corners(o->vt, o->nv, o->tr, w / o->page[0], h / o->page[1], cs);
  const uint32_t *t = o->ix; const float wide = (float)W2 + 1, high = (float)H2 + 1;
  for (int g = 0; g < o->nr; g++) { Run *r = &o->run[g]; const double *q = o->runs + g * 6; r->add = q[1] != 0; double cf[4] = {q[2] * q[5], q[3] * q[5], q[4] * q[5], q[5]}; r->tint = 0; for (int c = 0; c < 4; c++) { r->cf[c] = (float)cf[c]; r->c[c] = (int16_t)k15(cf[c]); if (cf[c] < 0.99999) r->tint = 1; }
    for (int m_ = (int)q[0] / 3; m_ > 0; m_--, t += 3) { const float *a = cs + (size_t)t[0] * 4, *b = cs + (size_t)t[1] * 4, *c = cs + (size_t)t[2] * 4;
      const float y0 = min3(a[1], b[1], c[1]), y2 = max3(a[1], b[1], c[1]), x0 = min3(a[0], b[0], c[0]), x2 = max3(a[0], b[0], c[0]); if (!(y2 > 0 && x2 > 0 && y0 < high && x0 < wide)) continue;
      Tri *T = &o->tri[n]; T->y0 = (int)ceilf((y0 < 0 ? 0 : y0) - 0.5f); T->y1 = (int)ceilf((y2 > high ? high : y2) - 0.5f); T->x0 = (int)ceilf((x0 < 0 ? 0 : x0) - 0.5f); T->x1 = (int)ceilf((x2 > wide ? wide : x2) - 0.5f); if (T->y1 > H2) T->y1 = H2; if (T->x1 > W2) T->x1 = W2; if (T->y1 <= T->y0 || T->x1 <= T->x0) continue;
      const float ex = b[0] - a[0], ey = b[1] - a[1], fx = c[0] - a[0], fy = c[1] - a[1]; const double D = (double)ex * fy - (double)fx * ey; if (D == 0) continue; const double R = 1 / D;
      const float eu = b[2] - a[2], fu = c[2] - a[2], ev = b[3] - a[3], fv = c[3] - a[3]; float ux = (float)(((double)eu * fy - (double)fu * ey) * R), uy = (float)(((double)fu * ex - (double)eu * fx) * R), vx = (float)(((double)ev * fy - (double)fv * ey) * R), vy = (float)(((double)fv * ex - (double)ev * fx) * R);
      const float *p0 = a, *p1 = b, *p2 = c; if (p0[1] > p1[1]) { const float *z = p0; p0 = p1; p1 = z; } if (p1[1] > p2[1]) { const float *z = p1; p1 = p2; p2 = z; } if (p0[1] > p1[1]) { const float *z = p0; p0 = p1; p1 = z; }
      T->x[0] = p0[0]; T->x[1] = p1[0]; T->x[2] = p2[0]; T->y[0] = p0[1]; T->y[1] = p1[1]; T->y[2] = p2[1];
      T->s02 = (p2[0] - p0[0]) / (p2[1] - p0[1]); T->s01 = p1[1] > p0[1] ? (p1[0] - p0[0]) / (p1[1] - p0[1]) : 0; T->s12 = p2[1] > p1[1] ? (p2[0] - p1[0]) / (p2[1] - p1[1]) : 0;
      float u0 = min3(a[2], b[2], c[2]), u1 = max3(a[2], b[2], c[2]), v0 = min3(a[3], b[3], c[3]), v1 = max3(a[3], b[3], c[3]); T->in = u0 > -16000 && u1 < 16000 && v0 > -16000 && v1 < 16000;      /* the fast rows limit every position themselves; only the numbers have to fit */
      T->u = p0[2]; T->v = p0[3]; T->turned = 0; float wu = (float)w, wv = (float)h;
      if (o->q2 && T->in && mag(vx) > mag(ux)) { const double U[3] = {a[2], b[2], c[2]}, Z[3] = {a[3], b[3], c[3]}; turn(o, (uint8_t *)o->q2, o->has, U, Z); T->turned = 1;
#define SWAP(p, q) { const float z = p; p = q; q = z; }
        SWAP(ux, vx) SWAP(uy, vy) SWAP(T->u, T->v) SWAP(u0, v0) SWAP(u1, v1) SWAP(wu, wv) }
#undef SWAP
      T->ux = ux; T->uy = uy; T->vx = vx; T->vy = vy; const float step = mag(ux), lu = step * NP + mag(uy) + 0.02f, lv = mag(vx) * NP + mag(vy) + 0.02f;
      T->near_ = mag(vx) > step ? 0 : step * 3 < 1.99f ? 1 : step < 1.99f ? 2 : 0;      /* first and last of 4 samples less than 2 texels apart: at most 4 neighbouring texels are needed */
      T->flat = mag(vx) * 3 < 0.96f; T->safe = T->in && u0 - lu >= 0 && u1 + lu <= wu && v0 - lv >= 0 && v1 + lv <= wv;      /* safe: every group of samples lies inside the texture */
      T->run = g; for (int b = T->y0 / (BAND * ss); b <= (T->y1 - 1) / (BAND * ss); b++) o->bstart[b + 1]++; n++; } }
  o->ntri = n; for (int b = 0; b < J->bands; b++) { o->bstart[b + 1] += o->bstart[b]; at[b] = o->bstart[b]; }
  o->bin = (int *)room(&J->bins[k], sizeof(int) * (o->bstart[J->bands] + 1)); if (!o->bin) return 0;
  for (int k = 0; k < n; k++) for (int b = o->tri[k].y0 / (BAND * ss); b <= (o->tri[k].y1 - 1) / (BAND * ss); b++) o->bin[at[b]++] = k;
  return 1; }
/* Particles (event_particles.py): textured parallelograms blended into a render texture. out = W points per row, 4 floats (rows b0 to b1 are written where particles lie); every row starts with the clear colour and alpha 0,
   colour and alpha are blended alike (SrcAlpha / OneMinusSrcAlpha or, add, SrcAlpha / One, limited to 1), at the end the colour is multiplied by alpha (what a RawImage adds to the picture).
   mode 1: out is a picture (3 floats per point are changed, alpha ignored), nothing is cleared or multiplied.
   par, 23 numbers each: y0 y1 x0 x1, texture width and height, matrix point -> texture point (6), matrix point -> position in the parallelogram 0..1 (6), colour (3) and alpha per texture step, add */
typedef float F4 __attribute__((vector_size(16))); typedef uint8_t B4 __attribute__((vector_size(4)));
static inline F4 texel(const uint8_t *t, int w, int x, int y) { B4 b; memcpy(&b, t + ((size_t)y * w + x) * 4, 4); return __builtin_convertvector(b, F4); }
static void inside(double a, double b, double *lo, double *hi) { if (a == 0) { if (b < 0 || b >= 1) *hi = *lo; return; } double p = -b / a, q = (1 - b) / a; if (p > q) { double z = p; p = q; q = z; } if (p > *lo) *lo = p; if (q < *hi) *hi = q; }
typedef float F8 __attribute__((vector_size(32), aligned(4)));
/* One upright quad (texture rows parallel to the picture rows) on the rows b0..b1: the two texture rows a picture row lies between are stretched to its width once and kept while the picture rows stay between them. */
static void upright(float *out, int W, int b0, int b1, const double *q, const uint8_t *t, float *buf) {
  const double *M = q + 6, *U = q + 12; int w = (int)q[4], h = (int)q[5], add = q[22] != 0, have[2] = {-1, -1}, xa0 = -1, xb0 = -1; F4 c = {(float)q[18], (float)q[19], (float)q[20], (float)q[21]}; float *R[2] = {buf, buf + (size_t)W * 4};
  int ya = (int)q[0] > b0 ? (int)q[0] : b0, yb = (int)q[1] < b1 ? (int)q[1] : b1;
  for (int y = ya; y < yb; y++) {
    double lo = q[2], hi = q[3]; inside(U[0], U[1] * y + U[2], &lo, &hi); inside(U[3], U[4] * y + U[5], &lo, &hi); int xa = (int)ceil(lo), xb = (int)ceil(hi); if (xa >= xb) continue;
    if (xa != xa0 || xb != xb0) { have[0] = have[1] = -1; xa0 = xa; xb0 = xb; }
    float ux = (float)M[0], u = (float)(M[0] * xa + M[1] * y + M[2]), v = (float)(M[3] * xa + M[4] * y + M[5]), fv = floorf(v); int y0 = (int)fv, y1 = y0 + 1, n = xb - xa; fv = v - fv; y0 = y0 < 0 ? 0 : y0 >= h ? h - 1 : y0; y1 = y1 < 0 ? 0 : y1 >= h ? h - 1 : y1;
    if (have[1] == y0 || have[0] == y1) { float *z = R[0]; R[0] = R[1]; R[1] = z; int k = have[0]; have[0] = have[1]; have[1] = k; }
    for (int k = 0; k < 2; k++) { int yy = k ? y1 : y0; if (have[k] == yy) continue; have[k] = yy; float *r = R[k];
      for (int x = 0; x < n; x++) { float su = u + ux * x, fu = floorf(su); int x0 = (int)fu, x1 = x0 + 1; fu = su - fu; x0 = x0 < 0 ? 0 : x0 >= w ? w - 1 : x0; x1 = x1 < 0 ? 0 : x1 >= w ? w - 1 : x1; F4 a = texel(t, w, x0, yy), p = (a + (texel(t, w, x1, yy) - a) * fu) * c; memcpy(r + x * 4, &p, 16); } }
    float *d = out + ((size_t)y * W + xa) * 4; const float *A = R[0], *B = R[1]; int x = 0; const F8 one = {1, 1, 1, 1, 1, 1, 1, 1};
    for (; x + 2 <= n; x += 2) { F8 a, b, e; memcpy(&a, A + x * 4, 32); memcpy(&b, B + x * 4, 32); memcpy(&e, d + x * 4, 32); a += (b - a) * fv; F8 al = __builtin_shufflevector(a, a, 3, 3, 3, 3, 7, 7, 7, 7);
      e = add ? e + a * al : e + (a - e) * al; __typeof__(e > one) m = e > one; e = (F8)(((__typeof__(m))e & ~m) | ((__typeof__(m))one & m)); memcpy(d + x * 4, &e, 32); }
    for (; x < n; x++) for (int k = 3, z = 0; z < 1; z++) { float p[4]; for (int i = 0; i < 4; i++) p[i] = A[x * 4 + i] + (B[x * 4 + i] - A[x * 4 + i]) * fv; for (int i = 0; i < 4; i++) { float e = d[x * 4 + i]; e = add ? e + p[i] * p[k] : e + (p[i] - e) * p[k]; d[x * 4 + i] = e > 1 ? 1 : e; } } } }

#if defined(__AVX2__)
/* a turned quad, one row, 8 points at once (the same calculation as the loop for single points in soft_quads); returns the first point that is left */
static int turned8(float *row, const uint8_t *t, int w, int h, int xa, int xb, float u, float v, float ux, float vx, const double *col, int add) {
  const __m256 st = _mm256_setr_ps(0, 1, 2, 3, 4, 5, 6, 7), one = _mm256_set1_ps(1.f), zf = _mm256_setzero_ps(); const __m256i w1 = _mm256_set1_epi32(w - 1), h1 = _mm256_set1_epi32(h - 1), z = _mm256_setzero_si256(), i1 = _mm256_set1_epi32(1), ff = _mm256_set1_epi32(255), wi = _mm256_set1_epi32(w); int x = xa;
  for (; x + 8 <= xb; x += 8) { __m256 k = _mm256_add_ps(_mm256_set1_ps((float)(x - xa)), st), su = _mm256_add_ps(_mm256_set1_ps(u), _mm256_mul_ps(_mm256_set1_ps(ux), k)), sv = _mm256_add_ps(_mm256_set1_ps(v), _mm256_mul_ps(_mm256_set1_ps(vx), k)), fu = _mm256_floor_ps(su), fv = _mm256_floor_ps(sv);
    __m256i x0 = _mm256_cvttps_epi32(fu), y0 = _mm256_cvttps_epi32(fv), x1 = _mm256_add_epi32(x0, i1), y1 = _mm256_add_epi32(y0, i1); fu = _mm256_sub_ps(su, fu); fv = _mm256_sub_ps(sv, fv);
    x0 = _mm256_min_epi32(_mm256_max_epi32(x0, z), w1); x1 = _mm256_min_epi32(_mm256_max_epi32(x1, z), w1); y0 = _mm256_mullo_epi32(_mm256_min_epi32(_mm256_max_epi32(y0, z), h1), wi); y1 = _mm256_mullo_epi32(_mm256_min_epi32(_mm256_max_epi32(y1, z), h1), wi);
    int32_t o[4][8]; _mm256_storeu_si256((__m256i *)o[0], _mm256_add_epi32(y0, x0)); _mm256_storeu_si256((__m256i *)o[1], _mm256_add_epi32(y0, x1)); _mm256_storeu_si256((__m256i *)o[2], _mm256_add_epi32(y1, x0)); _mm256_storeu_si256((__m256i *)o[3], _mm256_add_epi32(y1, x1));
    __m256i p[4]; for (int c = 0; c < 4; c++) { int32_t e[8]; for (int i = 0; i < 8; i++) memcpy(e + i, t + (size_t)o[c][i] * 4, 4); p[c] = _mm256_loadu_si256((const __m256i *)e); }
    __m256i any = _mm256_or_si256(_mm256_or_si256(p[0], p[1]), _mm256_or_si256(p[2], p[3])); if (_mm256_testz_si256(any, _mm256_set1_epi32((int)0xff000000u))) continue;      /* nothing to see here */
    __m256 q[4]; for (int c = 0; c < 4; c++) { const __m128i sh = _mm_cvtsi32_si128(c * 8); __m256 g[4]; for (int j = 0; j < 4; j++) g[j] = _mm256_cvtepi32_ps(_mm256_and_si256(_mm256_srl_epi32(p[j], sh), ff));
      __m256 a = _mm256_add_ps(g[0], _mm256_mul_ps(_mm256_sub_ps(g[1], g[0]), fu)), b = _mm256_add_ps(g[2], _mm256_mul_ps(_mm256_sub_ps(g[3], g[2]), fu)); q[c] = _mm256_mul_ps(_mm256_add_ps(a, _mm256_mul_ps(_mm256_sub_ps(b, a), fv)), _mm256_set1_ps((float)col[c])); }
    const __m256 al = _mm256_max_ps(q[3], zf); __m256 l0 = _mm256_unpacklo_ps(q[0], q[1]), l1 = _mm256_unpackhi_ps(q[0], q[1]), l2 = _mm256_unpacklo_ps(q[2], q[3]), l3 = _mm256_unpackhi_ps(q[2], q[3]);
    __m256 m[4] = {_mm256_shuffle_ps(l0, l2, 0x44), _mm256_shuffle_ps(l0, l2, 0xee), _mm256_shuffle_ps(l1, l3, 0x44), _mm256_shuffle_ps(l1, l3, 0xee)}, n[4] = {_mm256_permute_ps(al, 0x00), _mm256_permute_ps(al, 0x55), _mm256_permute_ps(al, 0xaa), _mm256_permute_ps(al, 0xff)};
    for (int j = 0; j < 4; j++) { const int i = j & 1, hi = j >> 1; __m256 P = hi ? _mm256_permute2f128_ps(m[i * 2], m[i * 2 + 1], 0x31) : _mm256_permute2f128_ps(m[i * 2], m[i * 2 + 1], 0x20), A = hi ? _mm256_permute2f128_ps(n[i * 2], n[i * 2 + 1], 0x31) : _mm256_permute2f128_ps(n[i * 2], n[i * 2 + 1], 0x20);
      float *D = row + (size_t)(x + j * 2) * 4; __m256 d = _mm256_loadu_ps(D); d = _mm256_add_ps(d, _mm256_mul_ps(add ? P : _mm256_sub_ps(P, d), A)); _mm256_storeu_ps(D, _mm256_min_ps(d, one)); } }
  return x; }
#endif

API void soft_quads(float *out, int W, int b0, int b1, int mode, float clear, int n, const double *par, const uint8_t *const *tex) {
  float *buf = 0; int all = 1; for (int i = 0; i < n; i++) if (par[i * 23 + 7] != 0 || par[i * 23 + 9] != 0 || par[i * 23 + 13] != 0 || par[i * 23 + 15] != 0) all = 0;
  if (all && (buf = malloc((size_t)W * 32 + 32))) {      /* same order for every point as below, but one quad at a time */
    int *e = malloc(sizeof(int) * 2 * (b1 - b0)); if (!e) { free(buf); goto slow; }
    for (int y = b0; y < b1; y++) { int l = W, r = 0; const double *q = par; for (int i = 0; i < n; i++, q += 23) if (y >= q[0] && y < q[1]) { if (q[2] < l) l = (int)q[2]; if (q[3] > r) r = (int)q[3]; } e[(y - b0) * 2] = l; e[(y - b0) * 2 + 1] = r;
      if (!mode) { float *row = out + (size_t)y * W * 4; for (int x = l; x < r; x++) { row[x * 4] = row[x * 4 + 1] = row[x * 4 + 2] = clear; row[x * 4 + 3] = 0; } } }
    for (int i = 0; i < n; i++) upright(out, W, b0, b1, par + i * 23, tex[i], buf);
    if (!mode) for (int y = b0; y < b1; y++) { float *row = out + (size_t)y * W * 4; for (int x = e[(y - b0) * 2]; x < e[(y - b0) * 2 + 1]; x++) { float al = row[x * 4 + 3]; row[x * 4] *= al; row[x * 4 + 1] *= al; row[x * 4 + 2] *= al; } }
    free(e); free(buf); return; }
slow:;
  for (int y = b0; y < b1; y++) { int a = W, b = 0; const double *q = par;
    for (int i = 0; i < n; i++, q += 23) if (y >= q[0] && y < q[1]) { if (q[2] < a) a = (int)q[2]; if (q[3] > b) b = (int)q[3]; }
    if (a >= b) continue;
    float *row = out + (size_t)y * W * 4; if (!mode) for (int x = a; x < b; x++) { row[x * 4] = row[x * 4 + 1] = row[x * 4 + 2] = clear; row[x * 4 + 3] = 0; }
    q = par;
    for (int i = 0; i < n; i++, q += 23) { if (!(y >= q[0] && y < q[1])) continue;
      const double *M = q + 6, *U = q + 12; double lo = q[2], hi = q[3]; inside(U[0], U[1] * y + U[2], &lo, &hi); inside(U[3], U[4] * y + U[5], &lo, &hi); int xa = (int)ceil(lo), xb = (int)ceil(hi); if (xa >= xb) continue;
      int w = (int)q[4], h = (int)q[5]; float ux = (float)M[0], vx = (float)M[3], u = (float)(M[0] * xa + M[1] * y + M[2]), v = (float)(M[3] * xa + M[4] * y + M[5]); const uint8_t *t = tex[i]; F4 c = {(float)q[18], (float)q[19], (float)q[20], (float)q[21]}, one = {1, 1, 1, 1}; int add = q[22] != 0;
      int x = xa;
#if defined(__AVX2__)
      x = turned8(row, t, w, h, xa, xb, u, v, ux, vx, q + 18, add);
#endif
      for (; x < xb; x++) { float su = u + ux * (x - xa), sv = v + vx * (x - xa), fu = floorf(su), fv = floorf(sv); int x0 = (int)fu, y0 = (int)fv, x1 = x0 + 1, y1 = y0 + 1; fu = su - fu; fv = sv - fv;
        x0 = x0 < 0 ? 0 : x0 >= w ? w - 1 : x0; x1 = x1 < 0 ? 0 : x1 >= w ? w - 1 : x1; y0 = y0 < 0 ? 0 : y0 >= h ? h - 1 : y0; y1 = y1 < 0 ? 0 : y1 >= h ? h - 1 : y1;
        F4 p = (texel(t, w, x0, y0) * (1 - fu) + texel(t, w, x1, y0) * fu) * (1 - fv) + (texel(t, w, x0, y1) * (1 - fu) + texel(t, w, x1, y1) * fu) * fv; p *= c; float al = p[3]; if (al <= 0) continue;
        F4 d; memcpy(&d, row + x * 4, 16); d = add ? d + p * al : d + (p - d) * al; __typeof__(d > one) m = d > one; d = (F4)(((__typeof__(m))d & ~m) | ((__typeof__(m))one & m)); memcpy(row + x * 4, &d, 16); } }
    if (!mode) for (int x = a; x < b; x++) { float al = row[x * 4 + 3]; row[x * 4] *= al; row[x * 4 + 1] *= al; row[x * 4 + 2] *= al; } } }

/* Smoke of the volcano weather (weather_volcano.Embers.light): noise in n sizes from tables of random numbers, smooth between them. su, sv = still coordinates of every point; q = sum of the noise, out = light that is added (3 floats per point). */
API void soft_embers(const float *su, const float *sv, float dx, float dy, int W, int y0, int y1, int n, const double *par, const float *const *lat, const float *aura, float gain, float *q, float *out) {
  for (int y = y0; y < y1; y++) { const float *u = su + (size_t)y * W, *v = sv + (size_t)y * W; float *Q = q + (size_t)y * W, *O = out + (size_t)y * W * 3; for (int x = 0; x < W; x++) Q[x] = 0;
    for (int k = 0; k < n; k++) { float s = (float)par[k * 5], g = (float)par[k * 5 + 1]; int x0 = (int)par[k * 5 + 2], yy = (int)par[k * 5 + 3], st = (int)par[k * 5 + 4]; const float *T = lat[k];
      for (int x = 0; x < W; x++) { float a = (u[x] + dx) * s, b = (v[x] + dy) * s, fa = floorf(a), fb = floorf(b); const float *p = T + (size_t)((int)fb - yy) * st + ((int)fa - x0); a -= fa; b -= fb; a = a * a * (3 - 2 * a); b = b * b * (3 - 2 * b);
        float l = p[0] + (p[1] - p[0]) * a, r = p[st] + (p[st + 1] - p[st]) * a; Q[x] += (l + (r - l) * b) * g; } }
    for (int x = 0; x < W; x++) { float al = Q[x] * aura[3]; al = (al > 1 ? 1 : al) * gain; for (int c = 0; c < 3; c++) { float e = Q[x] * aura[c]; O[x * 3 + c] = (e < 0 ? 0 : e > 1 ? 1 : e) * al; } } } }

/* the same for soft_patch: out = 16 bit numbers (1.0 = ONE), 4 per point, opacity 0 (it only adds light) */
API void soft_embers16(const float *su, const float *sv, float dx, float dy, int W, int y0, int y1, int n, const double *par, const float *const *lat, const float *aura, float gain, float *q, int16_t *out) {
  for (int y = y0; y < y1; y++) { const float *u = su + (size_t)y * W, *v = sv + (size_t)y * W; float *Q = q + (size_t)y * W; int16_t *O = out + (size_t)y * W * 4; int x = 0;
#if defined(__AVX2__)
    const __m256 X = _mm256_set1_ps(dx), Y = _mm256_set1_ps(dy), three = _mm256_set1_ps(3), one = _mm256_set1_ps(1), zf = _mm256_setzero_ps(), big = _mm256_set1_ps(ONE);
    for (; x + 8 <= W; x += 8) { const __m256 uu = _mm256_add_ps(_mm256_loadu_ps(u + x), X), vv = _mm256_add_ps(_mm256_loadu_ps(v + x), Y); __m256 S = zf;
      for (int k = 0; k < n; k++) { const double *p = par + k * 5; const __m256 s = _mm256_set1_ps((float)p[0]); const float *T = lat[k]; __m256 a = _mm256_mul_ps(uu, s), b = _mm256_mul_ps(vv, s); const __m256 fa = _mm256_floor_ps(a), fb = _mm256_floor_ps(b);
        const __m256i at_ = _mm256_add_epi32(_mm256_mullo_epi32(_mm256_sub_epi32(_mm256_cvttps_epi32(fb), _mm256_set1_epi32((int)p[3])), _mm256_set1_epi32((int)p[4])), _mm256_sub_epi32(_mm256_cvttps_epi32(fa), _mm256_set1_epi32((int)p[2]))); int32_t o[8]; _mm256_storeu_si256((__m256i *)o, at_);
        a = _mm256_sub_ps(a, fa); b = _mm256_sub_ps(b, fb); a = _mm256_mul_ps(_mm256_mul_ps(a, a), _mm256_sub_ps(three, _mm256_add_ps(a, a))); b = _mm256_mul_ps(_mm256_mul_ps(b, b), _mm256_sub_ps(three, _mm256_add_ps(b, b)));
        __m256 c[4]; for (int r = 0; r < 2; r++) { const float *t = T + (r ? (int)p[4] : 0);      /* two neighbours with one load */
#define TWO(i, j) _mm_loadh_pi(_mm_loadl_pi(_mm_setzero_ps(), (const __m64 *)(t + o[i])), (const __m64 *)(t + o[j]))
          const __m256 l = _mm256_insertf128_ps(_mm256_castps128_ps256(TWO(0, 1)), TWO(4, 5), 1), h = _mm256_insertf128_ps(_mm256_castps128_ps256(TWO(2, 3)), TWO(6, 7), 1); c[r * 2] = _mm256_shuffle_ps(l, h, 0x88); c[r * 2 + 1] = _mm256_shuffle_ps(l, h, 0xDD); }
#undef TWO
        const __m256 l = _mm256_add_ps(c[0], _mm256_mul_ps(_mm256_sub_ps(c[1], c[0]), a)), r = _mm256_add_ps(c[2], _mm256_mul_ps(_mm256_sub_ps(c[3], c[2]), a)); S = _mm256_add_ps(S, _mm256_mul_ps(_mm256_add_ps(l, _mm256_mul_ps(_mm256_sub_ps(r, l), b)), _mm256_set1_ps((float)p[1]))); }
      _mm256_storeu_ps(Q + x, S); const __m256 al = _mm256_mul_ps(_mm256_mul_ps(_mm256_min_ps(_mm256_mul_ps(S, _mm256_set1_ps(aura[3])), one), _mm256_set1_ps(gain)), big); __m256i e[3];
      for (int c = 0; c < 3; c++) e[c] = _mm256_cvtps_epi32(_mm256_mul_ps(_mm256_max_ps(_mm256_min_ps(_mm256_mul_ps(S, _mm256_set1_ps(aura[c])), one), zf), al));
      const __m256i rg = _mm256_or_si256(e[0], _mm256_slli_epi32(e[1], 16)), l = _mm256_unpacklo_epi32(rg, e[2]), h = _mm256_unpackhi_epi32(rg, e[2]); _mm256_storeu_si256((__m256i *)(O + x * 4), _mm256_permute2x128_si256(l, h, 0x20)); _mm256_storeu_si256((__m256i *)(O + x * 4 + 16), _mm256_permute2x128_si256(l, h, 0x31)); }
#endif
    for (; x < W; x++) { float z = 0; for (int k = 0; k < n; k++) { const double *p = par + k * 5; const float s = (float)p[0]; float a = (u[x] + dx) * s, b = (v[x] + dy) * s, fa = floorf(a), fb = floorf(b); const int st = (int)p[4]; const float *t = lat[k] + (ptrdiff_t)((int)fb - (int)p[3]) * st + ((int)fa - (int)p[2]); a -= fa; b -= fb; a = a * a * (3 - 2 * a); b = b * b * (3 - 2 * b);
        const float l = t[0] + (t[1] - t[0]) * a, r = t[st] + (t[st + 1] - t[st]) * a; z += (l + (r - l) * b) * (float)p[1]; }
      Q[x] = z; float al = z * aura[3]; al = (al > 1 ? 1 : al) * gain * ONE; for (int c = 0; c < 3; c++) { const float e = z * aura[c]; O[x * 4 + c] = (int16_t)lrintf((e < 0 ? 0 : e > 1 ? 1 : e) * al); } O[x * 4 + 3] = 0; } } }

/* sparks of the volcano into the picture of soft_embers16: n points (px, py) in fields, U and V = fields of the columns and rows; lo, hi = brightness limits, tx = texture (4 numbers per point) */
API void soft_sparks(int n, const float *px, const float *py, const float *U, const float *V, int W, int H, float lo, float hi, const float *tx, const float *aura, const float *colour, float gain, const float *q, int16_t *out) {
  const double r = 1.0 - lo, du = (U[W - 1] - U[0]) / (W - 1), dv = (V[0] - V[H - 1]) / (H - 1);
  for (int i = 0; i < n; i++) { int xa = (int)ceil((px[i] - r - U[0]) / du), xb = (int)floor((px[i] + r - U[0]) / du) + 1, ya = (int)ceil((V[0] - py[i] - r) / dv), yb = (int)floor((V[0] - py[i] + r) / dv) + 1; xa = xa < 0 ? 0 : xa; xb = xb > W ? W : xb; ya = ya < 0 ? 0 : ya; yb = yb > H ? H : yb;
    for (int y = ya; y < yb; y++) for (int x = xa; x < xb; x++) { const float a = U[x] - px[i], b = V[y] - py[i]; float s = (1.f - sqrtf(a * a + b * b) - lo) / (hi - lo); s = s < 0 ? 0 : s > 1 ? 1 : s; s = s * s * (3 - 2 * s);
      const size_t p = (size_t)y * W + x; float z[4]; for (int c = 0; c < 4; c++) { z[c] = q[p] * aura[c] + s * tx[p * 4 + c] * colour[c]; if (z[c] < 0) z[c] = 0; } float al = z[3] * gain; al = (al > 1 ? 1 : al) * ONE;
      for (int c = 0; c < 3; c++) { const int16_t e = (int16_t)lrintf((z[c] > 1 ? 1 : z[c]) * al); if (e > out[p * 4 + c]) out[p * 4 + c] = e; } } } }
/* every row of the result lies between two rows of the source (W numbers each) */
API void soft_between(const float *rows, int W, int H, const int32_t *y0, const int32_t *y1, const float *f, float *out) {
  for (int y = 0; y < H; y++) { const float *a = rows + (size_t)y0[y] * W, *b = rows + (size_t)y1[y] * W; float *o = out + (size_t)y * W; const float g = f[y], h = 1 - g; IVDEP for (int x = 0; x < W; x++) o[x] = a[x] * h + b[x] * g; } }

/* n particles for the picture of J, 23 numbers each as in soft_quads (both lists are copied, the textures are not) */
API int soft_dots(Job *J, int n, const double *par, const int16_t *const *tex, int sheet) { if (J->n >= MAXO) return 1; Order *o = &J->o[J->n]; memset(o, 0, sizeof *o); o->tri = (Tri *)malloc(sizeof(double) * 23 * n + 8); o->run = (Run *)malloc(sizeof(void *) * n + 8); if (!o->tri || !o->run) { free(o->tri); free(o->run); memset(o, 0, sizeof *o); return 2; }
  memcpy(o->tri, par, sizeof(double) * 23 * n); memcpy(o->run, tex, sizeof(void *) * n); o->op = O_DOTS; o->i[0] = n; o->i[1] = sheet; J->n++; return 0; }
/* noise that moves particles (particles_shuriken.noise_velocity without its strength): p = n places (3 numbers each), r = random start (3), s = scroll, table = 512 numbers, out = n x 3 */
static void wave(const uint8_t *T, double x, double y, double z, double f, double *a, double *b) { static const signed char G[16][3] = {{1, 1, 0}, {-1, 1, 0}, {1, -1, 0}, {-1, -1, 0}, {1, 0, 1}, {-1, 0, 1}, {1, 0, -1}, {-1, 0, -1}, {0, 1, 1}, {0, -1, 1}, {0, 1, -1}, {0, -1, -1}, {1, 1, 0}, {-1, 1, 0}, {0, -1, 1}, {0, -1, -1}};
  double p[3] = {x * f, y * f, z * f}, r[3], u[2][3], d[2][3]; int I[3]; for (int k = 0; k < 3; k++) { double q = floor(p[k]); I[k] = (int)((int64_t)q & 255); q = r[k] = p[k] - q; double w = q * q * q * (q * (q * 6 - 15) + 10), v = 30 * q * q * (q - 1) * (q - 1); u[1][k] = w; u[0][k] = 1 - w; d[1][k] = v; d[0][k] = -v; }
  double A = 0, B = 0; for (int i = 0; i < 2; i++) for (int j = 0; j < 2; j++) for (int k = 0; k < 2; k++) { const signed char *g = G[T[T[T[I[0] + i] + I[1] + j] + I[2] + k] & 15]; double v = g[0] * (r[0] - i) + g[1] * (r[1] - j) + g[2] * (r[2] - k), xy = u[i][0] * u[j][1] * u[k][2]; A += d[i][0] * u[j][1] * u[k][2] * v + xy * g[0]; B += u[i][0] * d[j][1] * u[k][2] * v + xy * g[1]; }
  *a = f * A; *b = f * B; }
API void soft_noise(int n, const double *p, const double *r, double s, double f, int oct, double om, double os, const uint8_t *T, double *out) {
  for (int i = 0; i < n; i++, p += 3, out += 3) { double X = p[0] + 100 * r[0], Y = p[1] + 100 * r[1], Z = p[2] + 100 * r[2], a[6] = {0}, sum = 0, fk = f, w = 1;
    for (int k = 0; k < (oct < 1 ? 1 : oct); k++, fk *= os, w *= om) { double q[6]; wave(T, Z, Y, X + s, fk, q, q + 1); wave(T, X + 100, Z, Y + s, fk, q + 2, q + 3); wave(T, Y, X + 100, Z + s, fk, q + 4, q + 5); sum += w; for (int c = 0; c < 6; c++) a[c] += w * q[c]; }
    out[0] = (a[4] - a[3]) / sum; out[1] = (a[0] - a[5]) / sum; out[2] = (a[2] - a[1]) / sum; } }
API int soft_version(void) { return 8; }
