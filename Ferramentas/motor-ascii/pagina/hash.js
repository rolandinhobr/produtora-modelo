// Sorteio por célula igual em qualquer GPU. O fract(sin(...)) depende da precisão do sin de cada placa: no Mac e no PC ele dá
// números diferentes. Com filtro.hash = 'inteiro', os shaders usam PCG sobre os bits do float. O padrão continua o antigo,
// porque trocar o sorteio muda o desenho das letras do que já foi aprovado (o EP 01).
const PCG = `uint pcgM(uint v){ uint s = v * 747796405u + 2891336453u; uint w = ((s >> ((s >> 28u) + 4u)) ^ s) * 277803737u; return (w >> 22u) ^ w; }
float hi(vec2 p, uint s){ uvec2 b = floatBitsToUint(p); return float(pcgM(b.x ^ pcgM(b.y ^ s)) >> 8u) / 16777216.0; }
`;
const TROCAS = [
  ['float hs(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }', 'float hs(vec2 p){ return hi(p, 1u); }'],
  ['float h = fract(sin(dot(vec2(col, lin), vec2(12.9898, 78.233))) * 43758.5453);', 'float h = hi(vec2(col, lin), 2u);'],
  ['float g = fract(sin(dot(q, vec2(12.9898, 78.233))) * 43758.5453) + fract(sin(dot(q + 17.0, vec2(39.346, 11.135))) * 24634.6345) - 1.0;', 'float g = hi(q, 3u) + hi(q, 4u) - 1.0;'],
  ['float h1(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }', 'float h1(vec2 p){ return hi(p, 5u); }'],
  ['float h(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }', 'float h(vec2 p){ return hi(p, 6u); }'],
  ['float h(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233)) + semente) * 43758.5453); }', 'float h(vec2 p){ return hi(p, 7u + uint(semente)); }'],
  ['c += (h(vUv * 931.0) - 0.5) * 0.012;', 'c += (h(floor(gl_FragCoord.xy)) - 0.5) * 0.012;'],
];
export function comHash(src, cena) {
  if (cena?.filtro?.hash !== 'inteiro') return src;
  let s = src; for (const [a, b] of TROCAS) s = s.split(a).join(b);
  return PCG + s;
}
