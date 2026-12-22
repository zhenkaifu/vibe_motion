import React, {useEffect, useMemo, useRef} from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';

const seeded = (seed: number) => {
  const value = Math.sin(seed * 91.733) * 43758.5453;
  return value - Math.floor(value);
};

export const AmbientParticles: React.FC = () => {
  const frame = useCurrentFrame();
  const {width, height} = useVideoConfig();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const particles = useMemo(() => Array.from({length: 60}, (_, index) => ({
    x: seeded(index + 1),
    y: seeded(index + 101),
    radius: 0.7 + seeded(index + 201) * 1.8,
    speed: 0.08 + seeded(index + 301) * 0.2,
    phase: seeded(index + 401) * Math.PI * 2,
  })), []);

  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext('2d');
    if (!canvas || !context) return;
    context.clearRect(0, 0, width, height);

    context.save();
    context.strokeStyle = 'rgba(245, 158, 11, 0.075)';
    context.lineWidth = 1;
    for (let line = 0; line < 3; line += 1) {
      const drift = Math.sin(frame / 180 + line) * 36;
      context.beginPath();
      context.moveTo(-100, height * (0.25 + line * 0.22));
      context.bezierCurveTo(
        width * 0.25, height * (0.08 + line * 0.2) + drift,
        width * 0.7, height * (0.46 + line * 0.1) - drift,
        width + 100, height * (0.18 + line * 0.25),
      );
      context.stroke();
    }
    context.restore();

    for (const particle of particles) {
      const x = (particle.x * width + frame * particle.speed) % (width + 30) - 15;
      const y = particle.y * height + Math.sin(frame / 90 + particle.phase) * 14;
      const alpha = 0.12 + (Math.sin(frame / 45 + particle.phase) + 1) * 0.1;
      context.beginPath();
      context.fillStyle = `rgba(245, 158, 11, ${alpha})`;
      context.shadowColor = '#F59E0B';
      context.shadowBlur = 8;
      context.arc(x, y, particle.radius, 0, Math.PI * 2);
      context.fill();
    }
    context.shadowBlur = 0;
  }, [frame, height, particles, width]);

  return <canvas ref={canvasRef} width={width} height={height} style={{position: 'absolute', inset: 0}} />;
};
