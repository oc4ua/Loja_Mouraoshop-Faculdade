// Estimativa "Roda ou não roda?" (mesma regra do servidor, em app.py: estimar)
function estimarDesempenho(cpu, gpu, jogo, res, D) {
  if (!cpu) return { nivel: 'Escolha um processador', fps: '', classe: '', gargalo: null, razao: 0 };
  const video = gpu ? (gpu.nota_jogos || 0) : (cpu.video_integrado ? D.video_integrado : 0);
  if (!video) return { nivel: 'Sem vídeo', fps: 'precisa de placa de vídeo', classe: 'erro', gargalo: 'placa de vídeo', razao: 0 };
  const rGpu = video / (jogo.gpu * D.resolucoes[res]);
  const rCpu = (cpu.nota_jogos || 0) / jogo.cpu;
  const razao = Math.min(rGpu, rCpu);
  const n = D.niveis.find((x) => razao >= x[0]);
  let gargalo = null;
  if (razao < 1.5) gargalo = rGpu <= rCpu ? (gpu ? 'placa de vídeo' : 'vídeo integrado') : 'processador';
  return { nivel: n[1], fps: n[2], classe: n[3], gargalo, razao };
}
