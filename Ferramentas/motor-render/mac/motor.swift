// Motor do Mac (Produtora Rolandinho): o plano do motor.py vira vídeo numa passada, com o quadro na GPU do decode ao
// encode. AVAssetReader decodifica por hardware (H.264, HEVC, ProRes) direto para buffers que a GPU lê sem cópia;
// fontes que o hardware não lê (ou que pedem desentrelaçar, mudar cadência por mistura, filtros espaciais, girar)
// chegam pela reserva: um ffmpeg que entrega 4:4:4 de 16 bits por um pipe. Metal faz escala, cor (LUT 3D tetraédrica
// assada pelo motor.py, ou matriz) e composição em ponto flutuante, e o AVAssetWriter codifica no VideoToolbox.
// Nada aqui decide estética: escala, cor, opacidade e enquadramento vêm prontos do plano.
// Uso: motor-mac <plano.json> --de A --ate B --saida parte.mp4  |  motor-mac --sonda <arquivo> <formato>
import AVFoundation
import CoreVideo
import Foundation
import Metal
import MetalPerformanceShaders
import VideoToolbox

func morre(_ m: String) -> Never { FileHandle.standardError.write((m + "\n").data(using: .utf8)!); exit(1) }

func formatoPixel(_ f: String) -> OSType {
    switch f {
    case "420v": return kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange
    case "420f": return kCVPixelFormatType_420YpCbCr8BiPlanarFullRange
    case "x420": return kCVPixelFormatType_420YpCbCr10BiPlanarVideoRange
    case "xf20": return kCVPixelFormatType_420YpCbCr10BiPlanarFullRange
    case "xf22": return kCVPixelFormatType_422YpCbCr10BiPlanarFullRange
    case "422v": return kCVPixelFormatType_422YpCbCr8BiPlanarVideoRange
    case "422f": return kCVPixelFormatType_422YpCbCr8BiPlanarFullRange
    case "x422": return kCVPixelFormatType_422YpCbCr10BiPlanarVideoRange
    case "y416": return kCVPixelFormatType_4444AYpCbCr16
    default: morre("formato \(f) sem suporte")
    }
}

func trilhaVideo(_ asset: AVURLAsset) -> AVAssetTrack? {
    let s = DispatchSemaphore(value: 0)
    var tr: AVAssetTrack?
    Task { tr = try? await asset.loadTracks(withMediaType: .video).first; s.signal() }
    s.wait()
    return tr
}

// MARK: - sonda: o hardware abre este arquivo neste formato?
var args = CommandLine.arguments
if args.count >= 4 && args[1] == "--sonda" {
    let asset = AVURLAsset(url: URL(fileURLWithPath: args[2]))
    guard let tr = trilhaVideo(asset), let r = try? AVAssetReader(asset: asset) else { morre("não abriu") }
    let o = AVAssetReaderTrackOutput(track: tr, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: formatoPixel(args[3])])
    r.add(o)
    guard r.startReading() else { morre("leitura não começou: \(String(describing: r.error))") }
    for _ in 0..<3 {
        if let sb = o.copyNextSampleBuffer(), let pb = CMSampleBufferGetImageBuffer(sb) {
            if CVPixelBufferGetPixelFormatType(pb) == formatoPixel(args[3]) { print("ok"); exit(0) }
            morre("formato entregue diferente do pedido")
        }
    }
    morre("nenhum quadro: \(String(describing: r.error))")
}

// MARK: - plano
struct Fonte: Decodable {
    let arq: String; let via: String; let fmt: String?; let bits: Int; let w: Int; let h: Int
    let sub: [Int]?; let siting: [Double]?; let fps: Double?; let planos: [Int]?
}
struct LutInfo: Decodable { let arq: String; let n: Int }
struct Op: Decodable {
    let t: String; let f: String; let rect: [Double]?; let rect_q: [[Double]]?; let dst: [Int]
    let tb: [Int64]?; let pts_q: [Int64]?; let lut: String?; let mat: [[Double]]?
    let usa_alfa: Bool; let escala: String; let alfa_q: [Double]?; let ff: [String]?
}
struct Item: Decodable { let nome: String; let n0: Int; let n1: Int; let cobre: Bool; let ops: [Op] }
struct SaidaEnc: Decodable { let encoder: String; let via: String; let ff: [String]? }
struct Plano: Decodable {
    let W: Int; let H: Int; let fps: [Int]; let quadros: Int; let codec: String; let bits: Int; let sub: String
    let bitrate: Int; let cor: String; let fontes: [String: Fonte]; let luts: [String: LutInfo]; let itens: [Item]
    let saida_enc: SaidaEnc?
}

guard args.count >= 2 else { morre("uso: motor-mac plano.json --de A --ate B --saida x.mp4") }
func arg(_ k: String) -> String? { if let i = args.firstIndex(of: k), i + 1 < args.count { return args[i + 1] }; return nil }
let plano: Plano
do { plano = try JSONDecoder().decode(Plano.self, from: Data(contentsOf: URL(fileURLWithPath: args[1]))) }
catch { morre("plano ilegível: \(error)") }
let DE = Int(arg("--de") ?? "0")!, ATE = Int(arg("--ate") ?? String(plano.quadros))!
guard let SAIDA = arg("--saida") else { morre("falta --saida") }
let W = plano.W, H = plano.H
let FPS = Double(plano.fps[0]) / Double(plano.fps[1])

// MARK: - Metal
let dev = MTLCreateSystemDefaultDevice()!
let fila = dev.makeCommandQueue()!
let fonteMetal = """
#include <metal_stdlib>
using namespace metal;

// região da fonte -> float4 (c0, c1, c2, alfa) em coordenada = código / máximo (a escala da LUT)
struct Desemp { float2 orig; float escY; float escC; float2 sub; float2 sit; int modo; int h; int4 pl; };
// modo 0: biplanar (Y + CbCr), 1: y416 (A Y Cb Cr), 3: planar 16 bits empilhado (reserva: 4 planos em w × 4h)
kernel void desempacota(texture2d<float, access::sample> tY [[texture(0)]],
                        texture2d<float, access::sample> tC [[texture(1)]],
                        texture2d<float, access::write> sai [[texture(2)]],
                        constant Desemp &p [[buffer(0)]], uint2 g [[thread_position_in_grid]]) {
    if (g.x >= sai.get_width() || g.y >= sai.get_height()) return;
    constexpr sampler sl(coord::pixel, filter::linear, address::clamp_to_edge);
    constexpr sampler sn(coord::pixel, filter::nearest, address::clamp_to_edge);
    float2 X = p.orig + float2(g);
    float4 o;
    if (p.modo == 0) {
        float y = tY.sample(sn, X + 0.5).r * p.escY;
        // croma interpolado entre as amostras, como um decodificador mostra (a amostra j fica no pixel de luma
        // j·sub + sit). Na horizontal (co-situado) o pixel par devolve a amostra exata.
        float2 c = tC.sample(sl, (X - p.sit) / p.sub + 0.5).rg * p.escC;
        o = float4(y, c.x, c.y, 1.0);
    } else if (p.modo == 1) {
        float4 v = tY.sample(sn, X + 0.5);
        o = float4(v.g, v.b, v.a, v.r);
    } else {
        // modo 3: escY traz o número de colunas da grade de planos (1, 2 ou 4)
        int cols = int(p.escY);
        float hh = float(p.h), ww = float(tY.get_width() / uint(cols));
        float2 q = clamp(X, float2(0), float2(ww - 1, hh - 1)) + 0.5;
        int4 pl = p.pl;
        o = float4(tY.sample(sn, q + float2(float(pl.x % cols) * ww, float(pl.x / cols) * hh)).r,
                   tY.sample(sn, q + float2(float(pl.y % cols) * ww, float(pl.y / cols) * hh)).r,
                   tY.sample(sn, q + float2(float(pl.z % cols) * ww, float(pl.z / cols) * hh)).r,
                   tY.sample(sn, q + float2(float(pl.w % cols) * ww, float(pl.w / cols) * hh)).r);
    }
    sai.write(o, g);
}

struct Viz { float2 esc; float2 desl; };
kernel void vizinho(texture2d<float, access::read> ent [[texture(0)]], texture2d<float, access::write> sai [[texture(1)]],
                    constant Viz &p [[buffer(0)]], uint2 g [[thread_position_in_grid]]) {
    if (g.x >= sai.get_width() || g.y >= sai.get_height()) return;
    float2 s = floor((float2(g) + 0.5) * p.esc + p.desl);
    uint2 q = uint2(clamp(s, float2(0), float2(ent.get_width() - 1, ent.get_height() - 1)));
    sai.write(ent.read(q), g);
}

struct Comp { int2 dst; int2 tam; int modo_cor; int n; float alfa; int usa_alfa; float4 m0; float4 m1; float4 m2; };

// LUT 3D tetraédrica (a mesma interpolação do lut3d do ffmpeg); eixos x = Y, y = Cb, z = Cr
static inline float3 lut_tetra(texture3d<float, access::read> L, int n, float3 c) {
    float3 s = clamp(c, 0.0, 1.0) * float(n - 1);
    uint3 i0 = min(uint3(floor(s)), uint(n - 2)); uint3 i1 = i0 + 1;
    float3 d = s - float3(i0);
    float3 c000 = L.read(uint3(i0.x, i0.y, i0.z)).rgb, c111 = L.read(uint3(i1.x, i1.y, i1.z)).rgb;
    float3 r;
    if (d.x > d.y) {
        if (d.y > d.z) {
            float3 c100 = L.read(uint3(i1.x, i0.y, i0.z)).rgb, c110 = L.read(uint3(i1.x, i1.y, i0.z)).rgb;
            r = (1 - d.x) * c000 + (d.x - d.y) * c100 + (d.y - d.z) * c110 + d.z * c111;
        } else if (d.x > d.z) {
            float3 c100 = L.read(uint3(i1.x, i0.y, i0.z)).rgb, c101 = L.read(uint3(i1.x, i0.y, i1.z)).rgb;
            r = (1 - d.x) * c000 + (d.x - d.z) * c100 + (d.z - d.y) * c101 + d.y * c111;
        } else {
            float3 c001 = L.read(uint3(i0.x, i0.y, i1.z)).rgb, c101 = L.read(uint3(i1.x, i0.y, i1.z)).rgb;
            r = (1 - d.z) * c000 + (d.z - d.x) * c001 + (d.x - d.y) * c101 + d.y * c111;
        }
    } else {
        if (d.z > d.y) {
            float3 c001 = L.read(uint3(i0.x, i0.y, i1.z)).rgb, c011 = L.read(uint3(i0.x, i1.y, i1.z)).rgb;
            r = (1 - d.z) * c000 + (d.z - d.y) * c001 + (d.y - d.x) * c011 + d.x * c111;
        } else if (d.z > d.x) {
            float3 c010 = L.read(uint3(i0.x, i1.y, i0.z)).rgb, c011 = L.read(uint3(i0.x, i1.y, i1.z)).rgb;
            r = (1 - d.y) * c000 + (d.y - d.z) * c010 + (d.z - d.x) * c011 + d.x * c111;
        } else {
            float3 c010 = L.read(uint3(i0.x, i1.y, i0.z)).rgb, c110 = L.read(uint3(i1.x, i1.y, i0.z)).rgb;
            r = (1 - d.y) * c000 + (d.y - d.x) * c010 + (d.x - d.z) * c110 + d.z * c111;
        }
    }
    return r;
}

// camada (no tamanho de destino) -> cor (LUT ou matriz) -> mistura no quadro composto (u = código de 16 bits / 65536)
kernel void compoe(texture2d<float, access::read> cam [[texture(0)]],
                   texture3d<float, access::read> L [[texture(1)]],
                   texture2d<float, access::read_write> acc [[texture(2)]],
                   constant Comp &p [[buffer(0)]], uint2 g [[thread_position_in_grid]]) {
    if ((int)g.x >= p.tam.x || (int)g.y >= p.tam.y) return;
    int2 q = p.dst + int2(g);
    if (q.x < 0 || q.y < 0 || q.x >= (int)acc.get_width() || q.y >= (int)acc.get_height()) return;
    float4 v = cam.read(g);
    float3 c;
    if (p.modo_cor == 0) c = lut_tetra(L, p.n, v.rgb);
    else c = float3(dot(p.m0.xyz, v.rgb) + p.m0.w, dot(p.m1.xyz, v.rgb) + p.m1.w, dot(p.m2.xyz, v.rgb) + p.m2.w);
    c = clamp(c, 0.0, 65535.0 / 65536.0);
    float a = p.alfa * (p.usa_alfa ? clamp(v.a, 0.0, 1.0) : 1.0);
    if (a <= 0.0) return;
    float4 b = acc.read(uint2(q));
    acc.write(float4(mix(b.rgb, c, a), 1.0), uint2(q));
}

kernel void preto(texture2d<float, access::write> acc [[texture(0)]], uint2 g [[thread_position_in_grid]]) {
    if (g.x >= acc.get_width() || g.y >= acc.get_height()) return;
    acc.write(float4(4096.0 / 65536.0, 0.5, 0.5, 1.0), g);
}

// quadro composto -> planos do buffer de saída. bits 8: r8; 10: r16 com o código nos 10 bits altos; 16: y416
static inline float quant(float u, int bits) {
    float m = float(1 << bits);
    float c = clamp(rint(u * m), 0.0, m - 1.0);
    return bits == 8 ? c / 255.0 : (bits == 10 ? c * 64.0 / 65535.0 : c / 65535.0);
}
kernel void saida_y(texture2d<float, access::read> acc [[texture(0)]], texture2d<float, access::write> tY [[texture(1)]],
                    constant int &bits [[buffer(0)]], uint2 g [[thread_position_in_grid]]) {
    if (g.x >= tY.get_width() || g.y >= tY.get_height()) return;
    tY.write(float4(quant(acc.read(g).r, bits), 0, 0, 0), g);
}
// croma co-situado à esquerda na horizontal; no 4:2:0, média das duas linhas. Quando o quadro tem conteúdo escalado
// (p.z = 1), filtro [1 2 1]/4 no pixel par contra serrilhado de croma; sem escala, a amostra do pixel par (exata).
kernel void saida_c(texture2d<float, access::read> acc [[texture(0)]], texture2d<float, access::write> tC [[texture(1)]],
                    constant int4 &p [[buffer(0)]], uint2 g [[thread_position_in_grid]]) {
    if (g.x >= tC.get_width() || g.y >= tC.get_height()) return;
    int w = acc.get_width();
    int x = 2 * g.x, x0 = max(x - 1, 0), x1 = min(x + 1, w - 1);
    float2 c = 0;
    int linhas = p.y;
    for (int k = 0; k < linhas; k++) {
        uint y = g.y * linhas + k;
        if (p.z) c += 0.25 * acc.read(uint2(x0, y)).gb + 0.5 * acc.read(uint2(x, y)).gb + 0.25 * acc.read(uint2(x1, y)).gb;
        else c += acc.read(uint2(x, y)).gb;
    }
    c /= float(linhas);
    tC.write(float4(quant(c.x, p.x), quant(c.y, p.x), 0, 0), g);
}
kernel void saida_444(texture2d<float, access::read> acc [[texture(0)]], texture2d<float, access::write> t [[texture(1)]],
                      uint2 g [[thread_position_in_grid]]) {
    if (g.x >= t.get_width() || g.y >= t.get_height()) return;
    float3 v = acc.read(g).rgb;
    t.write(float4(1.0, quant(v.r, 16), quant(v.g, 16), quant(v.b, 16)), g);
}
"""
let lib: MTLLibrary
do { lib = try dev.makeLibrary(source: fonteMetal, options: nil) } catch { morre("Metal: \(error)") }
func pso(_ n: String) -> MTLComputePipelineState { try! dev.makeComputePipelineState(function: lib.makeFunction(name: n)!) }
let psDesemp = pso("desempacota"), psViz = pso("vizinho"), psCompoe = pso("compoe"), psPreto = pso("preto")
let psSaidaY = pso("saida_y"), psSaidaC = pso("saida_c"), psSaida444 = pso("saida_444")

struct Desemp {
    var orig: SIMD2<Float>; var escY: Float; var escC: Float; var sub: SIMD2<Float>; var sit: SIMD2<Float>
    var modo: Int32; var h: Int32; var pl: SIMD4<Int32>
}
struct Viz { var esc: SIMD2<Float>; var desl: SIMD2<Float> }
struct Comp {
    var dst: SIMD2<Int32>; var tam: SIMD2<Int32>; var modo_cor: Int32; var n: Int32; var alfa: Float; var usa_alfa: Int32
    var m0: SIMD4<Float>; var m1: SIMD4<Float>; var m2: SIMD4<Float>
}

func despacha(_ e: MTLComputeCommandEncoder, _ p: MTLComputePipelineState, _ w: Int, _ h: Int) {
    e.setComputePipelineState(p)
    e.dispatchThreadgroups(MTLSize(width: (w + 15) / 16, height: (h + 15) / 16, depth: 1),
                           threadsPerThreadgroup: MTLSize(width: 16, height: 16, depth: 1))
}

// texturas de trabalho reaproveitadas por tamanho
var reserva: [String: [MTLTexture]] = [:]
var emUso: [MTLTexture] = []
func textura(_ w: Int, _ h: Int) -> MTLTexture {
    let k = "\(w)x\(h)"
    if var l = reserva[k], let t = l.popLast() { reserva[k] = l; emUso.append(t); return t }
    let d = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba32Float, width: max(w, 1), height: max(h, 1), mipmapped: false)
    d.usage = [.shaderRead, .shaderWrite]; d.storageMode = .private
    let t = dev.makeTexture(descriptor: d)!
    emUso.append(t); return t
}
func devolveTexturas() {
    for t in emUso { reserva["\(t.width)x\(t.height)", default: []].append(t) }
    emUso.removeAll()
}

var cacheTex: CVMetalTextureCache?
CVMetalTextureCacheCreate(nil, nil, dev, nil, &cacheTex)
func texDe(_ pb: CVPixelBuffer, plano: Int, _ f: MTLPixelFormat, segurar: inout [CVMetalTexture]) -> MTLTexture {
    let w = CVPixelBufferGetWidthOfPlane(pb, plano), h = CVPixelBufferGetHeightOfPlane(pb, plano)
    var cv: CVMetalTexture?
    let r = CVMetalTextureCacheCreateTextureFromImage(nil, cacheTex!, pb, nil, f, w, h, plano, &cv)
    if r != kCVReturnSuccess { morre("CVMetalTexture falhou (\(r)) plano \(plano)") }
    segurar.append(cv!)
    return CVMetalTextureGetTexture(cv!)!
}

// MARK: - LUTs assadas (float32 [cr][cb][y][3])
var luts: [String: (MTLTexture, Int)] = [:]
for (id, li) in plano.luts {
    guard let d = try? Data(contentsOf: URL(fileURLWithPath: li.arq)) else { morre("LUT ilegível: \(li.arq)") }
    let n = li.n
    if d.count != n * n * n * 12 { morre("LUT com tamanho errado: \(li.arq)") }
    var rgba = [Float](repeating: 1, count: n * n * n * 4)
    d.withUnsafeBytes { (b: UnsafeRawBufferPointer) in
        let f = b.bindMemory(to: Float.self)
        for i in 0..<(n * n * n) { rgba[i * 4] = f[i * 3]; rgba[i * 4 + 1] = f[i * 3 + 1]; rgba[i * 4 + 2] = f[i * 3 + 2] }
    }
    let td = MTLTextureDescriptor()
    td.textureType = .type3D; td.pixelFormat = .rgba32Float; td.width = n; td.height = n; td.depth = n
    td.usage = .shaderRead; td.storageMode = .shared
    let t = dev.makeTexture(descriptor: td)!
    t.replace(region: MTLRegionMake3D(0, 0, 0, n, n, n), mipmapLevel: 0, slice: 0, withBytes: rgba,
              bytesPerRow: n * 16, bytesPerImage: n * n * 16)
    luts[id] = (t, n)
}
let lutVazia: MTLTexture = {
    let td = MTLTextureDescriptor(); td.textureType = .type3D; td.pixelFormat = .rgba32Float; td.width = 2; td.height = 2; td.depth = 2
    td.usage = .shaderRead; return dev.makeTexture(descriptor: td)!
}()

// MARK: - leitura por hardware
// Desmontar um AVAssetReader (cancelReading e a liberação) às vezes fica preso dentro do AVFoundation: em 13/11/2026
// as cinco partes do master da v9 do FIA pararam, cada uma, no quadro em que um item lido por hardware terminava, com
// o log do sistema parado em "FigAssetReaderTrackFinalize / Invalidate" (motor e ffmpeg em 0% de CPU). A desmontagem
// vai para uma fila de fundo: o render não espera por ela, e um leitor preso ali não segura o resto.
let filaDesmonta = DispatchQueue(label: "motor.desmonta", qos: .utility, attributes: .concurrent)
func desmonta(_ r: AVAssetReader?, _ o: AVAssetReaderTrackOutput?) {
    guard let r = r else { return }
    filaDesmonta.async { r.cancelReading(); _ = o }
}
// Lê uma fonte em ordem e entrega, para cada quadro k do item, o quadro cujo PTS o plano escolheu (a escolha é feita
// no motor.py). Depois do fim, segura o último; antes do primeiro, repete o primeiro.
final class LeitorHW {
    let fonte: Fonte; let ptsQ: [Int64]; let tbN: Double; let tbD: Double; let fpsSrc: Double
    var reader: AVAssetReader?; var out: AVAssetReaderTrackOutput?
    var atual: (pb: CVPixelBuffer, t: Int64)?
    var prox: (pb: CVPixelBuffer, t: Int64)?
    var fim = false
    var ultimoPts = -1e9
    var descartaPrimeiro = false
    let track: AVAssetTrack
    let asset: AVURLAsset

    init(_ f: Fonte, _ op: Op) {
        fonte = f; ptsQ = op.pts_q!; tbN = Double(op.tb![0]); tbD = Double(op.tb![1]); fpsSrc = f.fps ?? FPS
        // Leitura do NAS (SMB) às vezes falha por um instante e o AVFoundation diz "sem trilha" num arquivo bom
        //: reabre até 6 vezes, com espera crescente, antes de desistir.
        var a: AVURLAsset? = nil; var t: AVAssetTrack? = nil
        for i in 0..<6 {
            let x = AVURLAsset(url: URL(fileURLWithPath: f.arq), options: [AVURLAssetPreferPreciseDurationAndTimingKey: true])
            if let tr = trilhaVideo(x) { a = x; t = tr; break }
            FileHandle.standardError.write("motor: sem trilha de vídeo em \(f.arq); tentando de novo (\(i + 2)/6)\n".data(using: .utf8)!)
            Thread.sleep(forTimeInterval: 2.5 * Double(i + 1))
        }
        guard let a2 = a, let tr = t else { morre("sem trilha de vídeo: \(f.arq)") }
        asset = a2; track = tr
    }
    func alvo(_ k: Int) -> Int64 { ptsQ[min(max(k, 0), ptsQ.count - 1)] }
    func segundos(_ t: Int64) -> Double { Double(t) * tbN / tbD }
    func ticks(_ c: CMTime) -> Int64 { Int64((Double(c.value) * tbD / (Double(c.timescale) * tbN)).rounded()) }
    func abre(em t: Double) {
        desmonta(reader, out); reader = nil; out = nil
        let ini = max(0, t - 4 / fpsSrc)
        let r: AVAssetReader
        do { r = try AVAssetReader(asset: asset) } catch { morre("leitor: \(fonte.arq) \(error)") }
        r.timeRange = CMTimeRange(start: CMTime(seconds: ini, preferredTimescale: 600000), duration: .positiveInfinity)
        let o = AVAssetReaderTrackOutput(track: track, outputSettings: [
            kCVPixelBufferPixelFormatTypeKey as String: formatoPixel(fonte.fmt!),
            kCVPixelBufferMetalCompatibilityKey as String: true])
        o.alwaysCopiesSampleData = false
        r.add(o)
        if !r.startReading() { morre("leitura falhou: \(fonte.arq) \(String(describing: r.error))") }
        reader = r; out = o; fim = false; prox = nil; atual = nil
        descartaPrimeiro = ini > 0
        ultimoPts = t - 4 / fpsSrc
    }
    func le() -> (CVPixelBuffer, Int64)? {
        while let sb = out?.copyNextSampleBuffer() {
            guard let pb = CMSampleBufferGetImageBuffer(sb) else { continue }
            if descartaPrimeiro { descartaPrimeiro = false; continue }   // o 1º vem colado ao início do intervalo
            let c = CMSampleBufferGetPresentationTimeStamp(sb)
            ultimoPts = c.seconds
            return (pb, ticks(c))
        }
        fim = true
        return nil
    }
    func quadro(_ k: Int) -> CVPixelBuffer {
        let T = alvo(k)
        if reader == nil || (!fim && segundos(T) - ultimoPts > 1.5) { abre(em: segundos(T)) }
        while !fim && (prox == nil || prox!.t <= T) {
            if let p = prox, p.t <= T { atual = p; prox = nil }
            guard let (pb, t) = le() else { break }
            prox = (pb, t)
        }
        if let p = prox, p.t <= T { atual = p; prox = nil }
        if atual == nil, let p = prox { return p.pb }
        guard let a = atual else { morre("sem quadro: \(fonte.arq) k=\(k) pts=\(T)") }
        return a.pb
    }
    func fecha() { desmonta(reader, out); reader = nil; out = nil; atual = nil; prox = nil }
}

// MARK: - leitura pela reserva (ffmpeg -> 4:4:4 16 bits, quatro planos)
final class LeitorFF {
    let fonte: Fonte; let cmd: [String]
    var proc: Process?; var saida: FileHandle?
    let tex: MTLTexture
    var lidos = 0
    var fim = false
    let tamQuadro: Int
    var buf: [UInt8]
    let errArq: URL
    var cols = 1

    init(_ f: Fonte, _ op: Op) {
        fonte = f; cmd = op.ff!
        tamQuadro = f.w * f.h * 2 * 4
        buf = [UInt8](repeating: 0, count: tamQuadro)
        // os 4 planos numa textura: empilhados (w × 4h) ou, se passar do limite do Metal (16384), em grade de 2 ou 4
        // colunas
        guard let c = [1, 2, 4].first(where: { f.w * $0 <= 16384 && f.h * (4 / $0) <= 16384 }) else {
            morre("imagem grande demais para a reserva (\(f.w)x\(f.h), limite 16384 por lado): \(f.arq)")
        }
        cols = c
        let d = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .r16Unorm, width: f.w * c, height: f.h * (4 / c), mipmapped: false)
        d.usage = .shaderRead; d.storageMode = .shared
        tex = dev.makeTexture(descriptor: d)!
        errArq = FileManager.default.temporaryDirectory.appendingPathComponent("motor-ff-\(UUID().uuidString).log")
    }
    func abre() {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/env")
        p.arguments = cmd
        let pipe = Pipe()
        p.standardOutput = pipe
        FileManager.default.createFile(atPath: errArq.path, contents: nil)
        p.standardError = try? FileHandle(forWritingTo: errArq)
        p.standardInput = FileHandle.nullDevice
        do { try p.run() } catch { morre("ffmpeg não abriu: \(error)") }
        proc = p; saida = pipe.fileHandleForReading
    }
    func leUm() -> Bool {
        var n = 0
        while n < tamQuadro {
            let d = saida!.readData(ofLength: tamQuadro - n)
            if d.isEmpty { return false }
            d.copyBytes(to: &buf[n], count: d.count)
            n += d.count
        }
        let (w, h) = (fonte.w, fonte.h)
        buf.withUnsafeBytes { b in
            for i in 0..<4 {
                tex.replace(region: MTLRegionMake2D((i % cols) * w, (i / cols) * h, w, h), mipmapLevel: 0,
                            withBytes: b.baseAddress! + i * w * h * 2, bytesPerRow: w * 2)
            }
        }
        return true
    }
    func quadro(_ k: Int) -> MTLTexture {
        if proc == nil { abre() }
        while !fim && lidos <= k {
            if leUm() { lidos += 1 } else { fim = true }
        }
        if lidos == 0 {
            let e = (try? String(contentsOf: errArq, encoding: .utf8)) ?? ""
            morre("a reserva (ffmpeg) não entregou quadro de \(fonte.arq):\n\(e.suffix(1500))")
        }
        return tex
    }
    // Fecha o pipe ANTES de encerrar: o ffmpeg que ainda tem quadros (PNG com -loop 1, vídeo que segue depois do
    // item) está sempre parado no write() do pipe cheio, e o SIGTERM dele é reiniciado (SA_RESTART) dentro do write;
    // sem leitor ele recebe EPIPE e sai. Antes, o motor esperava para sempre (motor e ffmpeg em 0% de CPU, 13/11/2026).
    // Se mesmo assim não sair em 5 s, SIGKILL: nunca se espera sem prazo.
    func fecha() {
        try? saida?.close(); saida = nil
        if let p = proc {
            if p.isRunning { p.terminate() }
            var t = 0
            while p.isRunning && t < 500 { usleep(10000); t += 1 }
            if p.isRunning { kill(p.processIdentifier, SIGKILL) }
            p.waitUntilExit()
        }
        proc = nil
        try? FileManager.default.removeItem(at: errArq)
    }
}

// MARK: - escritor
// Duas vias, pelo veredito do /gpu que o motor.py leu: "nativo" = AVAssetWriter (VideoToolbox); "ff" = o quadro pronto
// sai do buffer por um pipe para o ffmpeg de software (libx264, libx265, prores_ks), com o comando montado no plano.
let urlSaida = URL(fileURLWithPath: SAIDA)
try? FileManager.default.removeItem(at: urlSaida)
let prores = plano.codec.hasPrefix("prores")
let viaFF = plano.saida_enc?.via == "ff"
let pfSaida: OSType = {
    switch (plano.sub, plano.bits) {
    case ("420", 8): return kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange
    case ("420", 10): return kCVPixelFormatType_420YpCbCr10BiPlanarVideoRange
    case ("422", 10): return kCVPixelFormatType_422YpCbCr10BiPlanarVideoRange
    default: return kCVPixelFormatType_4444AYpCbCr16
    }
}()
let atributosBuffer: [String: Any] = [
    kCVPixelBufferPixelFormatTypeKey as String: pfSaida, kCVPixelBufferWidthKey as String: W, kCVPixelBufferHeightKey as String: H,
    kCVPixelBufferMetalCompatibilityKey as String: true, kCVPixelBufferIOSurfacePropertiesKey as String: [:]]
var escritor: AVAssetWriter!
var entrada: AVAssetWriterInput!
var adaptador: AVAssetWriterInputPixelBufferAdaptor!
var poolFF: CVPixelBufferPool?
var procFF: Process?
var pipeFF: FileHandle?
let errFF = FileManager.default.temporaryDirectory.appendingPathComponent("motor-enc-\(UUID().uuidString).log")
if viaFF {
    signal(SIGPIPE, SIG_IGN)
    CVPixelBufferPoolCreate(nil, nil, atributosBuffer as CFDictionary, &poolFF)
    let p = Process()
    p.executableURL = URL(fileURLWithPath: "/usr/bin/env")
    p.arguments = plano.saida_enc!.ff!.map { $0 == "{saida}" ? SAIDA : $0 }
    let pipe = Pipe()
    p.standardInput = pipe
    p.standardOutput = FileHandle.nullDevice
    FileManager.default.createFile(atPath: errFF.path, contents: nil)
    p.standardError = try? FileHandle(forWritingTo: errFF)
    do { try p.run() } catch { morre("ffmpeg do encode não abriu: \(error)") }
    procFF = p; pipeFF = pipe.fileHandleForWriting
} else {
    do { escritor = try AVAssetWriter(outputURL: urlSaida, fileType: prores ? .mov : .mp4) } catch { morre("escritor: \(error)") }
    let (prim, trf, mat): (String, String, String) = {
        switch plano.cor {
        case "rec2020-pq": return (AVVideoColorPrimaries_ITU_R_2020, AVVideoTransferFunction_SMPTE_ST_2084_PQ, AVVideoYCbCrMatrix_ITU_R_2020)
        case "rec2020-hlg": return (AVVideoColorPrimaries_ITU_R_2020, AVVideoTransferFunction_ITU_R_2100_HLG, AVVideoYCbCrMatrix_ITU_R_2020)
        default: return (AVVideoColorPrimaries_ITU_R_709_2, AVVideoTransferFunction_ITU_R_709_2, AVVideoYCbCrMatrix_ITU_R_709_2)
        }
    }()
    let codecTipo: AVVideoCodecType = {
        switch plano.codec {
        case "h264": return .h264
        case "hevc", "hevc10": return .hevc
        case "prores422": return .proRes422
        case "prores422hq": return .proRes422HQ
        case "prores4444": return .proRes4444
        default: morre("codec \(plano.codec)")
        }
    }()
    var conf: [String: Any] = [AVVideoCodecKey: codecTipo, AVVideoWidthKey: W, AVVideoHeightKey: H,
                               AVVideoColorPropertiesKey: [AVVideoColorPrimariesKey: prim, AVVideoTransferFunctionKey: trf,
                                                           AVVideoYCbCrMatrixKey: mat]]
    if !prores {
        var comp: [String: Any] = [AVVideoAverageBitRateKey: plano.bitrate, AVVideoExpectedSourceFrameRateKey: Int(FPS.rounded()),
                                   AVVideoMaxKeyFrameIntervalKey: max(1, Int(FPS.rounded()) * 2)]
        comp[AVVideoProfileLevelKey] = plano.codec == "h264" ? AVVideoProfileLevelH264HighAutoLevel
            : (plano.bits == 10 ? kVTProfileLevel_HEVC_Main10_AutoLevel as String : kVTProfileLevel_HEVC_Main_AutoLevel as String)
        conf[AVVideoCompressionPropertiesKey] = comp
    }
    entrada = AVAssetWriterInput(mediaType: .video, outputSettings: conf)
    entrada.expectsMediaDataInRealTime = false
    entrada.mediaTimeScale = CMTimeScale(plano.fps[0])
    escritor.movieTimeScale = CMTimeScale(plano.fps[0])
    adaptador = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: entrada, sourcePixelBufferAttributes: atributosBuffer)
    escritor.add(entrada)
    if !escritor.startWriting() { morre("escritor: \(String(describing: escritor.error))") }
    escritor.startSession(atSourceTime: .zero)
}

// manda ao ffmpeg os planos do buffer, sem o preenchimento de fim de linha (nv12, p010le, p210le ou ayuv64le)
func escreveFF(_ pb: CVPixelBuffer) {
    CVPixelBufferLockBaseAddress(pb, .readOnly)
    defer { CVPixelBufferUnlockBaseAddress(pb, .readOnly) }
    var d = Data()
    let bpp = plano.bits == 8 ? 1 : 2
    if CVPixelBufferIsPlanar(pb) {
        for pl in 0..<CVPixelBufferGetPlaneCount(pb) {
            let base = CVPixelBufferGetBaseAddressOfPlane(pb, pl)!.assumingMemoryBound(to: UInt8.self)
            let passo = CVPixelBufferGetBytesPerRowOfPlane(pb, pl), h = CVPixelBufferGetHeightOfPlane(pb, pl)
            let util = CVPixelBufferGetWidthOfPlane(pb, pl) * bpp * (pl == 0 ? 1 : 2)
            for y in 0..<h { d.append(base + y * passo, count: util) }
        }
    } else {
        let base = CVPixelBufferGetBaseAddress(pb)!.assumingMemoryBound(to: UInt8.self)
        let passo = CVPixelBufferGetBytesPerRow(pb)
        for y in 0..<H { d.append(base + y * passo, count: W * 8) }
    }
    do { try pipeFF!.write(contentsOf: d) } catch {
        let e = (try? String(contentsOf: errFF, encoding: .utf8)) ?? ""
        morre("o ffmpeg do encode parou: \(e.suffix(1500))")
    }
}
let (cvPrim, cvTrf, cvMat): (CFString, CFString, CFString) = {
    switch plano.cor {
    case "rec2020-pq": return (kCVImageBufferColorPrimaries_ITU_R_2020, kCVImageBufferTransferFunction_SMPTE_ST_2084_PQ, kCVImageBufferYCbCrMatrix_ITU_R_2020)
    case "rec2020-hlg": return (kCVImageBufferColorPrimaries_ITU_R_2020, kCVImageBufferTransferFunction_ITU_R_2100_HLG, kCVImageBufferYCbCrMatrix_ITU_R_2020)
    default: return (kCVImageBufferColorPrimaries_ITU_R_709_2, kCVImageBufferTransferFunction_ITU_R_709_2, kCVImageBufferYCbCrMatrix_ITU_R_709_2)
    }
}()

// MARK: - render
let itens = plano.itens
var leitoresHW: [String: LeitorHW] = [:]
var leitoresFF: [String: LeitorFF] = [:]
let acc: MTLTexture = {
    let d = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba32Float, width: W, height: H, mipmapped: false)
    d.usage = [.shaderRead, .shaderWrite]; d.storageMode = .private
    return dev.makeTexture(descriptor: d)!
}()
let lanczos = MPSImageLanczosScale(device: dev)
let bilinear = MPSImageBilinearScale(device: dev)
let t0 = Date()
var tGpu = 0.0, tEnc = 0.0

func rectDe(_ op: Op, _ k: Int) -> [Double] {
    if let q = op.rect_q { return q[min(k, q.count - 1)] }
    return op.rect!
}

let ANTES = 20      // quadros: o leitor de um item abre antes de ele entrar
// O render roda numa thread de trabalho e a thread principal fica em dispatchMain(), atendendo a fila principal:
// o AVFoundation pode precisar dela ao abrir e desmontar leitores, e antes ninguém a atendia (ver desmonta()).
func renderizar() {
for n in DE..<ATE {
    for (i, it) in itens.enumerated() where n < it.n0 && it.n0 <= n + ANTES && it.n0 < ATE {
        for (j, op) in it.ops.enumerated() {
            let f = plano.fontes[op.f]!, ch = "\(i).\(j)"
            if f.via == "hw" && leitoresHW[ch] == nil { let l = LeitorHW(f, op); l.abre(em: l.segundos(l.alvo(0))); leitoresHW[ch] = l }
            if f.via == "ff" && leitoresFF[ch] == nil { let l = LeitorFF(f, op); l.abre(); leitoresFF[ch] = l }
        }
    }
    var ativos = [Int]()
    for (i, it) in itens.enumerated() where it.n0 <= n && n < it.n1 { ativos.append(i) }
    if let ult = ativos.lastIndex(where: { itens[$0].cobre }) { ativos = Array(ativos[ult...]) }
    for (k, l) in leitoresHW { let i = Int(k.split(separator: ".")[0])!; if !(itens[i].n0 - ANTES <= n && n < itens[i].n1) { l.fecha(); leitoresHW[k] = nil } }
    for (k, l) in leitoresFF { let i = Int(k.split(separator: ".")[0])!; if !(itens[i].n0 - ANTES <= n && n < itens[i].n1) { l.fecha(); leitoresFF[k] = nil } }
    var segurar = [CVMetalTexture]()
    let tg = Date()
    // decodifica antes de montar o comando (as leituras bloqueiam)
    var qHW: [String: CVPixelBuffer] = [:]
    var qFF: [String: MTLTexture] = [:]
    for i in ativos {
        let it = itens[i]
        for (j, op) in it.ops.enumerated() {
            let f = plano.fontes[op.f]!, ch = "\(i).\(j)"
            if f.via == "hw" {
                let l = leitoresHW[ch] ?? { let x = LeitorHW(f, op); leitoresHW[ch] = x; return x }()
                qHW[ch] = l.quadro(n - it.n0)
            } else {
                let l = leitoresFF[ch] ?? { let x = LeitorFF(f, op); leitoresFF[ch] = x; return x }()
                qFF[ch] = l.quadro(n - it.n0)
            }
        }
    }
    let cmd = fila.makeCommandBuffer()!
    do { let e = cmd.makeComputeCommandEncoder()!; e.setTexture(acc, index: 0); despacha(e, psPreto, W, H); e.endEncoding() }
    for i in ativos {
        let it = itens[i]
        let k = n - it.n0
        for (j, op) in it.ops.enumerated() {
            let f = plano.fontes[op.f]!, ch = "\(i).\(j)"
            let r = rectDe(op, k)
            let (dw, dh) = (op.dst[2], op.dst[3])
            if dw <= 0 || dh <= 0 { continue }
            let alfa = Float(op.alfa_q.map { $0[min(k, $0.count - 1)] } ?? 1)
            if alfa <= 0 { continue }
            // região da fonte a desempacotar (com margem para o filtro de escala)
            let direto = op.escala == "nenhuma"
            let fx = r[2] / Double(dw), fy = r[3] / Double(dh)
            let mx = direto ? 0 : Int(ceil(3 * max(fx, 1))) + 2, my = direto ? 0 : Int(ceil(3 * max(fy, 1))) + 2
            let bx = direto ? Int(r[0]) : max(0, Int(floor(r[0])) - mx), by = direto ? Int(r[1]) : max(0, Int(floor(r[1])) - my)
            let bx1 = direto ? bx + dw : min(f.w, Int(ceil(r[0] + r[2])) + mx)
            let by1 = direto ? by + dh : min(f.h, Int(ceil(r[1] + r[3])) + my)
            let bw = max(1, bx1 - bx), bh = max(1, by1 - by)
            let reg = textura(bw, bh)
            var dp = Desemp(orig: SIMD2(Float(bx), Float(by)), escY: 1, escC: 1, sub: SIMD2(1, 1), sit: .zero, modo: 0,
                            h: Int32(f.h), pl: SIMD4(0, 1, 2, 3))
            let e = cmd.makeComputeCommandEncoder()!
            if f.via == "hw" {
                let pb = qHW[ch]!
                if f.fmt == "y416" {
                    let t = texDe(pb, plano: 0, .rgba16Unorm, segurar: &segurar)
                    dp.modo = 1
                    e.setTexture(t, index: 0); e.setTexture(t, index: 1)
                } else {
                    let dez = f.fmt!.hasPrefix("x")
                    let ty = texDe(pb, plano: 0, dez ? .r16Unorm : .r8Unorm, segurar: &segurar)
                    let tc = texDe(pb, plano: 1, dez ? .rg16Unorm : .rg8Unorm, segurar: &segurar)
                    let esc: Float = dez ? Float(65535.0 / (64.0 * 1023.0)) : 1
                    dp.escY = esc; dp.escC = esc
                    let s = f.sub ?? [2, 2], st = f.siting ?? [0, 0.5]
                    dp.sub = SIMD2(Float(s[0]), Float(s[1])); dp.sit = SIMD2(Float(st[0]), Float(st[1]))
                    e.setTexture(ty, index: 0); e.setTexture(tc, index: 1)
                }
            } else {
                let t = qFF[ch]!
                let p = f.planos ?? [0, 1, 2, 3]
                dp.escY = Float(leitoresFF[ch]!.cols)
                dp.modo = 3; dp.pl = SIMD4(Int32(p[0]), Int32(p[1]), Int32(p[2]), Int32(p[3]))
                e.setTexture(t, index: 0); e.setTexture(t, index: 1)
            }
            e.setTexture(reg, index: 2)
            e.setBytes(&dp, length: MemoryLayout<Desemp>.stride, index: 0)
            despacha(e, psDesemp, bw, bh); e.endEncoding()
            // escala: retângulo da fonte -> destino
            var cam = reg
            if !direto {
                cam = textura(dw, dh)
                let sx = Double(dw) / r[2], sy = Double(dh) / r[3]
                if op.escala == "vizinho" {
                    var v = Viz(esc: SIMD2(Float(r[2] / Double(dw)), Float(r[3] / Double(dh))),
                                desl: SIMD2(Float(r[0] - Double(bx)), Float(r[1] - Double(by))))
                    let ev = cmd.makeComputeCommandEncoder()!
                    ev.setTexture(reg, index: 0); ev.setTexture(cam, index: 1); ev.setBytes(&v, length: MemoryLayout<Viz>.stride, index: 0)
                    despacha(ev, psViz, dw, dh); ev.endEncoding()
                } else {
                    var tr = MPSScaleTransform(scaleX: sx, scaleY: sy, translateX: -(r[0] - Double(bx)) * sx, translateY: -(r[1] - Double(by)) * sy)
                    let esc: MPSImageScale = op.escala == "bilinear" ? bilinear : lanczos
                    withUnsafePointer(to: &tr) { p in
                        esc.scaleTransform = p
                        esc.encode(commandBuffer: cmd, sourceTexture: reg, destinationTexture: cam)
                    }
                }
            }
            // cor + composição
            var cp = Comp(dst: SIMD2(Int32(op.dst[0]), Int32(op.dst[1])), tam: SIMD2(Int32(dw), Int32(dh)), modo_cor: 1, n: 2,
                          alfa: alfa, usa_alfa: op.usa_alfa ? 1 : 0, m0: .zero, m1: .zero, m2: .zero)
            var lt = lutVazia
            if let lid = op.lut {
                guard let (t, nl) = luts[lid] else { morre("LUT \(lid) não está no plano") }
                cp.modo_cor = 0; cp.n = Int32(nl); lt = t
            } else if let m = op.mat {
                cp.m0 = SIMD4(Float(m[0][0]), Float(m[0][1]), Float(m[0][2]), Float(m[0][3]))
                cp.m1 = SIMD4(Float(m[1][0]), Float(m[1][1]), Float(m[1][2]), Float(m[1][3]))
                cp.m2 = SIMD4(Float(m[2][0]), Float(m[2][1]), Float(m[2][2]), Float(m[2][3]))
            }
            let e2 = cmd.makeComputeCommandEncoder()!
            e2.setTexture(cam, index: 0); e2.setTexture(lt, index: 1); e2.setTexture(acc, index: 2)
            e2.setBytes(&cp, length: MemoryLayout<Comp>.stride, index: 0)
            despacha(e2, psCompoe, dw, dh); e2.endEncoding()
        }
    }
    // saída
    var pbOut: CVPixelBuffer?
    if viaFF {
        CVPixelBufferPoolCreatePixelBuffer(nil, poolFF!, &pbOut)
    } else {
        while adaptador.pixelBufferPool == nil { usleep(1000) }
        CVPixelBufferPoolCreatePixelBuffer(nil, adaptador.pixelBufferPool!, &pbOut)
    }
    guard let pbo = pbOut else { morre("sem buffer de saída") }
    CVBufferSetAttachment(pbo, kCVImageBufferColorPrimariesKey, cvPrim, .shouldPropagate)
    CVBufferSetAttachment(pbo, kCVImageBufferTransferFunctionKey, cvTrf, .shouldPropagate)
    CVBufferSetAttachment(pbo, kCVImageBufferYCbCrMatrixKey, cvMat, .shouldPropagate)
    let e = cmd.makeComputeCommandEncoder()!
    e.setTexture(acc, index: 0)
    if plano.sub == "444" {
        e.setTexture(texDe(pbo, plano: 0, .rgba16Unorm, segurar: &segurar), index: 1)
        despacha(e, psSaida444, W, H)
    } else {
        CVBufferSetAttachment(pbo, kCVImageBufferChromaLocationTopFieldKey, kCVImageBufferChromaLocation_Left, .shouldPropagate)
        let dez = plano.bits == 10
        var bits = Int32(plano.bits)
        e.setTexture(texDe(pbo, plano: 0, dez ? .r16Unorm : .r8Unorm, segurar: &segurar), index: 1)
        e.setBytes(&bits, length: 4, index: 0)
        despacha(e, psSaidaY, W, H)
        let tc = texDe(pbo, plano: 1, dez ? .rg16Unorm : .rg8Unorm, segurar: &segurar)
        let escalado = ativos.contains { i in itens[i].ops.contains { $0.escala != "nenhuma" } }
        var pc = SIMD4<Int32>(Int32(plano.bits), plano.sub == "420" ? 2 : 1, escalado ? 1 : 0, 0)
        e.setTexture(tc, index: 1)
        e.setBytes(&pc, length: MemoryLayout<SIMD4<Int32>>.stride, index: 0)
        despacha(e, psSaidaC, tc.width, tc.height)
    }
    e.endEncoding()
    cmd.commit()
    cmd.waitUntilCompleted()
    if let err = cmd.error { morre("GPU: \(err)") }
    tGpu += Date().timeIntervalSince(tg)
    devolveTexturas()
    let te = Date()
    if viaFF {
        escreveFF(pbo)
    } else {
        while !entrada.isReadyForMoreMediaData { usleep(300) }
        if !adaptador.append(pbo, withPresentationTime: CMTime(value: CMTimeValue((n - DE) * plano.fps[1]), timescale: CMTimeScale(plano.fps[0]))) {
            morre("append falhou no quadro \(n): \(String(describing: escritor.error))")
        }
    }
    tEnc += Date().timeIntervalSince(te)
    if (n - DE) % 300 == 0 && n > DE {
        let dt = Date().timeIntervalSince(t0)
        FileHandle.standardError.write("[\(DE)-\(ATE)] \(n - DE)/\(ATE - DE) \(String(format: "%.1f", Double(n - DE) / max(dt, 0.001))) q/s\n".data(using: .utf8)!)
    }
    segurar.removeAll()
}
for (_, l) in leitoresHW { l.fecha() }
for (_, l) in leitoresFF { l.fecha() }
if viaFF {
    try? pipeFF!.close()
    procFF!.waitUntilExit()
    let e = (try? String(contentsOf: errFF, encoding: .utf8)) ?? ""
    try? FileManager.default.removeItem(at: errFF)
    if procFF!.terminationStatus != 0 { morre("o ffmpeg do encode falhou (\(procFF!.terminationStatus)): \(e.suffix(1500))") }
} else {
    entrada.markAsFinished()
    let fimS = DispatchSemaphore(value: 0)
    escritor.finishWriting { fimS.signal() }
    fimS.wait()
    if escritor.status != AVAssetWriter.Status.completed { morre("escritor terminou com \(escritor.status.rawValue): \(String(describing: escritor.error))") }
}
let dt = Date().timeIntervalSince(t0)
print(String(format: "[%d-%d] %d quadros em %.1f s (%.1f q/s) · decode+gpu %.1f s · encode %@ %.1f s",
             DE, ATE, ATE - DE, dt, Double(ATE - DE) / max(dt, 0.001), tGpu, plano.saida_enc?.encoder ?? "nativo", tEnc))
exit(0)
}
let trabalho = Thread { renderizar() }
trabalho.stackSize = 64 << 20
trabalho.start()
dispatchMain()
