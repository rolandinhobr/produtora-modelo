// Temas: chão, água, luz e vegetação. A cena escolhe pelo nome e pode sobrescrever qualquer campo.
export const TEMAS = {
  // Campina verde da referência (buildwithsid).
  campo: {
    chao: '#5f9445', manchas: ['#6ea04c', '#558a3e', '#79a855', '#84b05c', '#5a9648'],
    trilha: '#9a7a55', margem: '#8d8b80', leito: '#7d8f78', agua: '#6fb8ad',
    inscricao: '#e9e2c8', inscricaoBorda: '#5b4a33',
    nevoa: '#dfe8d6', nevoaPerto: 170, nevoaLonge: 360,
    sol: '#fff0d0', solForca: 3.2, ceu: '#d7e6ee', chaoLuz: '#6a7a4a', ceuForca: 1.0,
    relevo: 0.7,
    especies: [
      { tipo: 'arvoreBloco', n: 2200, escala: [0.8, 1.5], copas: ['#4f8a3a', '#5e9a40', '#76b04a', '#8cbc48', '#a2c850', '#b4d058', '#62a24c'] },
      { tipo: 'arbusto', n: 1600, escala: [0.6, 1.3], cores: ['#56803a', '#6f9a44', '#86a94c'] },
      { tipo: 'pedra', n: 300, escala: [0.5, 1.6], cores: ['#9a9a90', '#b2b0a4', '#878a80'] },
      { tipo: 'tufo', n: 3500, escala: [0.6, 1.2], cores: ['#5f8a3c', '#7aa04a', '#94b45a'] },
    ],
  },
  // Caatinga de Canudos: terra ocre, mandacaru, arbusto seco, umbuzeiro.
  sertao: {
    chao: '#ad9466', manchas: ['#bba274', '#9e8556', '#9a9268', '#c8b288', '#8a8058', '#a3a070', '#8f9466'],
    trilha: '#dcc8a0', margem: '#9c968a', leito: '#d6c39b', agua: '#6a8f7c',
    inscricao: '#f2ead6', inscricaoBorda: '#5a3e22',
    nevoa: '#efe2c6', nevoaPerto: 170, nevoaLonge: 360,
    sol: '#ffd9a0', solForca: 3.5, ceu: '#f3e7cf', chaoLuz: '#8a7050', ceuForca: 1.0,
    relevo: 0.9,
    especies: [
      { tipo: 'mandacaru', n: 1100, escala: [0.7, 1.5], cores: ['#5f8456', '#6f9160', '#7c9a68', '#56784e'] },
      { tipo: 'xiquexique', n: 700, escala: [0.6, 1.2], cores: ['#6d8a5c', '#7f9a66'] },
      { tipo: 'arbusto', n: 6500, escala: [0.5, 1.3], cores: ['#7e7a52', '#8f8a5c', '#6f7448', '#9c8d62', '#7a8a4e', '#6e8448', '#87985a'] },
      { tipo: 'tufo', n: 5000, escala: [0.7, 1.3], cores: ['#a39a5e', '#b4a66a', '#8f9456', '#c2b478'] },
      { tipo: 'umbuzeiro', n: 320, escala: [0.9, 1.5], copas: ['#5d7a3c', '#6c8644', '#4f6c36', '#7b9150'] },
      { tipo: 'pedra', n: 520, escala: [0.5, 1.8], cores: ['#a59c8c', '#bcb2a0', '#8f887c', '#b89f84'] },
    ],
  },
  // Andes, puna de Cajamarca (novembro, 2.700 m): verde-seco de altitude, rocha escura, neve só nos picos.
  andes: {
    chao: '#7f7a4a', manchas: ['#8b8552', '#6f6c42', '#9a8f5c', '#5e5e3c', '#a2915c', '#77784a'],
    campos: { n: 150, cores: ['#a39a54', '#b5a860', '#8c8a4a', '#5d5a3a', '#6e6a3e'], raio: [6, 26], alfa: [0.3, 0.7] },
    trilha: '#c8b48a', margem: '#8a8272', leito: '#a89c86', agua: '#4f8a94',
    inscricao: '#f4e8cc', inscricaoBorda: '#1e120a',
    nevoa: '#b9b6a0', nevoaPerto: 200, nevoaLonge: 520, ceuAlto: '#e8cf9a', ceuVisivel: true, nuvem: '#f6ead0',
    sol: '#fff0d4', solForca: 3.3, ceu: '#d9d6c4', chaoLuz: '#5c5a3c', ceuForca: 1.1, ambiente: 0.62, relevo: 1.4,
    alturas: [{ de: 22, ate: 34, cor: '#5e584c', borda: 6 }], chaoTextura: 8192,
    especies: [
      { tipo: 'tufo', n: 9000, escala: [0.8, 1.6], cores: ['#b8a95e', '#c6b66a', '#9c9650', '#a8a258', '#d4c070'] },
      { tipo: 'arbusto', n: 1600, escala: [0.4, 0.9], cores: ['#5e6a3e', '#6e7848', '#4e5a36'] },
      { tipo: 'arvoreBloco', n: 260, escala: [0.6, 1.1], copas: ['#4e6a3e', '#5e7a44', '#466038'] },
      { tipo: 'pedra', n: 1200, escala: [0.5, 2.0], cores: ['#6e685c', '#847c6e', '#5a5448', '#948a78'] },
    ],
  },
  // Campo de Waterloo, 18 de junho de 1815: lama da chuva da véspera, centeio alto, céu baixo.
  flandres: {
    chao: '#5d4a30', manchas: ['#6b5636', '#4e3d28', '#75603c', '#46371f', '#5a5a34', '#67683c'],
    campos: { n: 150, cores: ['#7a7a3e', '#8a8442', '#5e6234', '#3e3020', '#4a3a24'], raio: [6, 30], alfa: [0.3, 0.75] },
    trilha: '#7a6444', margem: '#6e6450', leito: '#5e5240', agua: '#5a7070',
    inscricao: '#f4e8cc', inscricaoBorda: '#1e120a',
    nevoa: '#a8a48e', nevoaPerto: 150, nevoaLonge: 420, ceuAlto: '#c9c3a8', ceuVisivel: true, nuvem: '#e4dfcc',
    sol: '#ffeccc', solForca: 2.7, ceu: '#cfcab4', chaoLuz: '#4a4630', ceuForca: 1.15, ambiente: 0.72, relevo: 1.0,
    especies: [
      { tipo: 'centeio', n: 9000, escala: [0.8, 1.2], cores: ['#a89a4e', '#b8a858', '#94904a', '#c4b262', '#7e8444'], aglomera: 0.5 },
      { tipo: 'tufo', n: 3000, escala: [0.6, 1.0], cores: ['#6e7a40', '#7e8848', '#5e6a38'] },
      { tipo: 'arvoreBloco', n: 130, escala: [0.9, 1.5], copas: ['#46603a', '#527040', '#3e5634'] },
    ],
  },
  // Sertão com contraste: terra queimada contra capim dourado, cacto verde-azulado, sol baixo e sombra fria.
  sertaoOuro: {
    chao: '#b5854a', manchas: ['#c49650', '#9b6e3a', '#d1a55c', '#835a30', '#dcb468', '#a67842'],
    campos: { n: 170, cores: ['#efc558', '#f5d46e', '#e4b040', '#f8dc84', '#6e4324', '#7e4c28', '#94562a', '#5a361c'], raio: [5, 24], alfa: [0.35, 0.8] },
    rachaduras: { n: 2600, cor: '#4a2f16', alfa: 0.45 },
    trilha: '#f2e2b6', margem: '#c9a56a', leito: '#f6e8c0', agua: '#23908c',
    inscricao: '#fff4d0', inscricaoBorda: '#2c1608',
    nevoa: '#e8bf88', nevoaPerto: 180, nevoaLonge: 380, ceuAlto: '#2a74d0', ceuVisivel: true, nuvem: '#fff6e6',
    sol: '#ffe2b8', solForca: 3.3, ceu: '#9cc0ec', chaoLuz: '#7a5430', ceuForca: 1.1, ambiente: 0.62,
    relevo: 0.9,
    especies: [
      { tipo: 'mandacaru', n: 1100, escala: [0.7, 1.6], cores: ['#1c7a5e', '#25906c', '#166a52', '#30a078'] },
      { tipo: 'xiquexique', n: 700, escala: [0.6, 1.2], cores: ['#2f9a70', '#238260'] },
      { tipo: 'arbusto', n: 5200, escala: [0.5, 1.3], cores: ['#5a3a22', '#6e4626', '#7e5228', '#8c4a22', '#74722a', '#626426', '#a35a26'] },
      { tipo: 'tufo', n: 7000, escala: [0.7, 1.4], cores: ['#f4cc48', '#fadc62', '#e6b63c', '#d6a032', '#f6c63e'] },
      { tipo: 'umbuzeiro', n: 280, escala: [0.9, 1.5], copas: ['#3a7c38', '#468c3e', '#2e6c30', '#569c44'] },
      { tipo: 'umbuzeiro', n: 70, escala: [0.9, 1.4], copas: ['#f8cc2a', '#f0b820', '#fcd848'] },
      { tipo: 'pedra', n: 520, escala: [0.5, 1.8], cores: ['#a08a72', '#bca488', '#7c6c5c', '#b07a58'] },
    ],
  },
  // Sertão com o céu do papel do livro (parecer do diretor de arte, 02/11/2026): chão do sertaoOuro, vegetação menos
  // esmeralda, mandacaru verde-cinza; azul fica só em gente.
  sertaoPapel: {
    chao: '#b5854a', manchas: ['#c49650', '#9b6e3a', '#d1a55c', '#835a30', '#dcb468', '#a67842'],
    campos: { n: 170, cores: ['#efc558', '#f5d46e', '#e4b040', '#f8dc84', '#6e4324', '#7e4c28', '#94562a', '#5a361c'], raio: [5, 24], alfa: [0.35, 0.8] },
    rachaduras: { n: 2600, cor: '#4a2f16', alfa: 0.45 },
    trilha: '#ecd9aa', margem: '#c9a56a', leito: '#efdcae', agua: '#5f8a7a',
    inscricao: '#f4e8cc', inscricaoBorda: '#1e120a',
    nevoa: '#c98a3c', nevoaPerto: 170, nevoaLonge: 360, ceuAlto: '#e8cf9a', ceuVisivel: true, nuvem: '#f6ead0',
    sol: '#ffe0b0', solForca: 3.4, ceu: '#e6d4b0', chaoLuz: '#7a5430', ceuForca: 1.1, ambiente: 0.6,
    relevo: 0.9,
    especies: [
      { tipo: 'mandacaru', n: 900, escala: [0.7, 1.4], cores: ['#4f6b4a', '#5a7752', '#46613f', '#62805a'] },
      { tipo: 'xiquexique', n: 700, escala: [0.6, 1.2], cores: ['#5a7a50', '#4c6a46'] },
      { tipo: 'arbusto', n: 5200, escala: [0.5, 1.3], cores: ['#5a3a22', '#6e4626', '#7e5228', '#8c4a22', '#6e7a4a', '#5f6a40', '#a35a26'] },
      { tipo: 'tufo', n: 7000, escala: [0.7, 1.4], cores: ['#e8c45a', '#f0d070', '#d8a844', '#c99a3a', '#e6b84a'] },
      { tipo: 'umbuzeiro', n: 280, escala: [0.9, 1.5], copas: ['#5f7a44', '#6e7a4a', '#55703e', '#6a8450'] },
      { tipo: 'umbuzeiro', n: 50, escala: [0.9, 1.4], copas: ['#e8bc3a', '#dcae30'] },
      { tipo: 'pedra', n: 520, escala: [0.5, 1.8], cores: ['#a08a72', '#bca488', '#7c6c5c', '#b07a58'] },
    ],
  },
};
// Puna alta (Potosí, 4.000 m): o tema dos Andes sem árvore: só capim, arbusto rasteiro e pedra
TEMAS.puna = { ...TEMAS.andes, especies: TEMAS.andes.especies.filter((e) => e.tipo !== 'arvoreBloco') };
