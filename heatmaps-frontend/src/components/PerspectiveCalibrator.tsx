import { Fragment, useEffect, useRef, useState } from 'react';
import { Stage, Layer, Image as KonvaImage, Circle, Line, Text } from 'react-konva';
import type { KonvaEventObject } from 'konva/lib/Node';
import type { Point } from '../types';
import { buildHomographyFile, downloadHomographyFile, parseHomographyFile } from '../utils/homographyFile';

const STAGE_MAX_WIDTH = 640;
const POINT_COLOR = '#22c55e';
const MIN_ZOOM = 1;
const MAX_ZOOM = 8;
const ZOOM_STEP = 1.15;
const BUTTON_ZOOM_STEP = 1.5;
const inputClasses = 'border border-gray-300 rounded px-2 py-1 w-24';
const buttonClasses =
  'inline-flex items-center justify-center rounded-md border border-gray-300 px-3 py-1.5 text-sm font-medium hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed';

interface PerspectiveCalibratorProps {
  videoUrl: string;
  onSubmit: (cameraPoints: Point[], realWorldPoints: Point[]) => void;
  onSkip: () => void;
  error?: string | null;
}

/** Grabs a static frame from the uploaded video and lets the user mark a
 * 4-point polygon on it, then collects the matching real-world coordinates
 * for each point — sent to the backend to compute the perspective
 * transformation matrix for this video.
 *
 * Zoom/pan is a pure Konva stage transform (scale + position): `points` are
 * always stored in unzoomed stage coordinates, so the `/ scale` conversion to
 * natural video pixels in `handleSubmit`/export is unaffected by zoom. */
export function PerspectiveCalibrator({ videoUrl, onSubmit, onSkip, error }: PerspectiveCalibratorProps) {
  const [frameImage, setFrameImage] = useState<HTMLImageElement | null>(null);
  const [naturalSize, setNaturalSize] = useState<{ width: number; height: number } | null>(null);
  const [points, setPoints] = useState<Point[]>([]);
  const [realWorldInputs, setRealWorldInputs] = useState<[string, string][]>([
    ['', ''],
    ['', ''],
    ['', ''],
    ['', ''],
  ]);
  const [zoom, setZoom] = useState(1);
  const [stagePos, setStagePos] = useState({ x: 0, y: 0 });
  const [fileMessage, setFileMessage] = useState<{ kind: 'error' | 'warning' | 'info'; text: string } | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let cancelled = false;
    const video = document.createElement('video');
    video.crossOrigin = 'anonymous';
    video.muted = true;
    video.playsInline = true;
    video.preload = 'auto';
    // Off-screen but not display:none — some browsers won't decode frames
    // for a video element that's never actually rendered.
    video.style.position = 'fixed';
    video.style.width = '1px';
    video.style.height = '1px';
    video.style.opacity = '0';
    video.style.pointerEvents = 'none';
    document.body.appendChild(video);

    const captureFrame = () => {
      if (cancelled) return;
      const canvas = document.createElement('canvas');
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.drawImage(video, 0, 0);
      const img = new Image();
      img.onload = () => {
        if (cancelled) return;
        setFrameImage(img);
        setNaturalSize({ width: video.videoWidth, height: video.videoHeight });
      };
      img.src = canvas.toDataURL('image/png');
    };

    const handleLoadedData = () => {
      video.currentTime = Math.min(0.1, video.duration || 0);
    };

    video.addEventListener('loadeddata', handleLoadedData);
    video.addEventListener('seeked', captureFrame);
    video.src = videoUrl;

    return () => {
      cancelled = true;
      video.removeEventListener('loadeddata', handleLoadedData);
      video.removeEventListener('seeked', captureFrame);
      document.body.removeChild(video);
    };
  }, [videoUrl]);

  const stageWidth = naturalSize ? Math.min(STAGE_MAX_WIDTH, naturalSize.width) : STAGE_MAX_WIDTH;
  const scale = naturalSize ? stageWidth / naturalSize.width : 1;
  const stageHeight = naturalSize ? naturalSize.height * scale : 360;

  /** Keeps the zoomed image covering the whole viewport (no empty margins). */
  const clampPos = (pos: { x: number; y: number }, z: number) => ({
    x: Math.min(0, Math.max(stageWidth - stageWidth * z, pos.x)),
    y: Math.min(0, Math.max(stageHeight - stageHeight * z, pos.y)),
  });

  /** Zooms so that the screen-space `anchor` point stays fixed under the cursor. */
  const zoomAround = (newZoomRaw: number, anchor: { x: number; y: number }) => {
    const newZoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, newZoomRaw));
    const worldX = (anchor.x - stagePos.x) / zoom;
    const worldY = (anchor.y - stagePos.y) / zoom;
    setZoom(newZoom);
    setStagePos(clampPos({ x: anchor.x - worldX * newZoom, y: anchor.y - worldY * newZoom }, newZoom));
  };

  const resetZoom = () => {
    setZoom(1);
    setStagePos({ x: 0, y: 0 });
  };

  const stageCenter = { x: stageWidth / 2, y: stageHeight / 2 };

  const handleWheel = (e: KonvaEventObject<WheelEvent>) => {
    e.evt.preventDefault();
    const pointer = e.target.getStage()?.getPointerPosition();
    if (!pointer) return;
    const factor = e.evt.deltaY < 0 ? ZOOM_STEP : 1 / ZOOM_STEP;
    zoomAround(zoom * factor, pointer);
  };

  const handleStageDrag = (e: KonvaEventObject<DragEvent>) => {
    const stage = e.target.getStage();
    // Point drags bubble up to the Stage too — only react to the Stage itself.
    if (!stage || e.target !== stage) return;
    setStagePos({ x: stage.x(), y: stage.y() });
  };

  const handleStageClick = (e: KonvaEventObject<MouseEvent | TouchEvent>) => {
    if (points.length >= 4) return;
    const stage = e.target.getStage();
    if (!stage) return;
    // Clicking an existing point (to drag it) must not add a new one.
    if (e.target !== stage && e.target.getClassName() !== 'Image') return;
    // Relative position accounts for the stage zoom/pan transform.
    const pos = stage.getRelativePointerPosition();
    if (!pos) return;
    setPoints((prev) => [...prev, [pos.x, pos.y]]);
  };

  const handlePointDragMove = (index: number, e: KonvaEventObject<DragEvent>) => {
    const { x, y } = e.target.position();
    setPoints((prev) => prev.map((p, i) => (i === index ? [x, y] : p)));
  };

  const updateRealWorld = (index: number, axis: 0 | 1, value: string) => {
    setRealWorldInputs((prev) =>
      prev.map((pair, i) => (i === index ? (axis === 0 ? [value, pair[1]] : [pair[0], value]) : pair)),
    );
  };

  const realWorldComplete = realWorldInputs.every(
    ([x, y]) => x !== '' && y !== '' && !Number.isNaN(Number(x)) && !Number.isNaN(Number(y)),
  );
  const readyToSubmit = points.length === 4 && realWorldComplete;

  const toCameraPoints = (): Point[] => points.map(([x, y]) => [x / scale, y / scale]);
  const toRealWorldPoints = (): Point[] => realWorldInputs.map(([x, y]) => [Number(x), Number(y)]);

  const handleSubmit = () => {
    if (!readyToSubmit) return;
    onSubmit(toCameraPoints(), toRealWorldPoints());
  };

  const handleExport = () => {
    if (!readyToSubmit) return;
    downloadHomographyFile(buildHomographyFile(toCameraPoints(), toRealWorldPoints(), naturalSize));
    setFileMessage({ kind: 'info', text: 'Wyeksportowano kalibrację do pliku homography.json.' });
  };

  const handleImportFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    // Reset so selecting the same file again still fires onChange.
    e.target.value = '';
    if (!file || !naturalSize) return;
    try {
      const parsed = parseHomographyFile(await file.text());
      setPoints(parsed.camera_points.map(([x, y]) => [x * scale, y * scale]));
      setRealWorldInputs(parsed.real_world_points.map(([x, y]) => [String(x), String(y)]));
      resetZoom();
      const size = parsed.image_size;
      if (size && (size.width !== naturalSize.width || size.height !== naturalSize.height)) {
        setFileMessage({
          kind: 'warning',
          text: `Zaimportowano, ale rozdzielczość w pliku (${size.width}×${size.height}) różni się od wideo (${naturalSize.width}×${naturalSize.height}). Sprawdź położenie punktów.`,
        });
      } else {
        setFileMessage({ kind: 'info', text: 'Zaimportowano kalibrację z pliku.' });
      }
    } catch (err) {
      setFileMessage({ kind: 'error', text: err instanceof Error ? err.message : 'Nie udało się wczytać pliku.' });
    }
  };

  const markerRadius = 7 / zoom;
  const markerStroke = 2 / zoom;
  const labelSize = 16 / zoom;

  return (
    <div className="flex flex-col gap-4 items-center w-full max-w-[720px]">
      <h2 className="text-xl font-medium">Kalibracja perspektywy</h2>
      <p className="text-sm text-gray-500 text-center max-w-md">
        Zaznacz 4 punkty na klatce wideo tworzące czworokąt, a następnie podaj odpowiadające im rzeczywiste
        współrzędne (w metrach), w tej samej kolejności. Przybliżaj kółkiem myszy lub przyciskami, a po
        przybliżeniu przesuwaj obraz przeciągając.
      </p>

      {!frameImage && <p>⏳ Wczytywanie klatki wideo...</p>}

      {frameImage && naturalSize && (
        <>
          <div className="flex flex-row items-center gap-2">
            <button
              type="button"
              onClick={() => zoomAround(zoom / BUTTON_ZOOM_STEP, stageCenter)}
              disabled={zoom <= MIN_ZOOM}
              className={buttonClasses}
              aria-label="Oddal"
            >
              −
            </button>
            <span className="w-14 text-center text-sm tabular-nums">{Math.round(zoom * 100)}%</span>
            <button
              type="button"
              onClick={() => zoomAround(zoom * BUTTON_ZOOM_STEP, stageCenter)}
              disabled={zoom >= MAX_ZOOM}
              className={buttonClasses}
              aria-label="Przybliż"
            >
              +
            </button>
            <button type="button" onClick={resetZoom} disabled={zoom === 1} className={buttonClasses}>
              Resetuj (100%)
            </button>
          </div>

          <Stage
            width={stageWidth}
            height={stageHeight}
            scaleX={zoom}
            scaleY={zoom}
            x={stagePos.x}
            y={stagePos.y}
            draggable={zoom > 1}
            dragBoundFunc={(pos) => clampPos(pos, zoom)}
            onDragMove={handleStageDrag}
            onDragEnd={handleStageDrag}
            onWheel={handleWheel}
            onClick={handleStageClick}
            onTap={handleStageClick}
            className={`border border-gray-300 rounded overflow-hidden ${zoom > 1 ? 'cursor-grab' : 'cursor-crosshair'}`}
          >
            <Layer>
              <KonvaImage image={frameImage} width={stageWidth} height={stageHeight} />
              {points.length > 1 && (
                <Line
                  points={points.flat()}
                  stroke={POINT_COLOR}
                  strokeWidth={markerStroke}
                  closed={points.length === 4}
                  listening={false}
                />
              )}
              {points.map(([x, y], i) => (
                <Fragment key={i}>
                  <Circle
                    x={x}
                    y={y}
                    radius={markerRadius}
                    fill={POINT_COLOR}
                    stroke="white"
                    strokeWidth={markerStroke}
                    draggable
                    onDragMove={(e) => handlePointDragMove(i, e)}
                  />
                  <Text
                    x={x + 10 / zoom}
                    y={y - 20 / zoom}
                    text={String(i + 1)}
                    fill={POINT_COLOR}
                    fontSize={labelSize}
                    fontStyle="bold"
                    listening={false}
                  />
                </Fragment>
              ))}
            </Layer>
          </Stage>
        </>
      )}

      <div className="flex flex-row flex-wrap justify-center gap-2">
        <button
          type="button"
          onClick={() => setPoints([])}
          disabled={points.length === 0}
          className={buttonClasses}
        >
          Wyczyść punkty
        </button>
        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          disabled={!naturalSize}
          className={buttonClasses}
        >
          Importuj z JSON
        </button>
        <button type="button" onClick={handleExport} disabled={!readyToSubmit} className={buttonClasses}>
          Eksportuj do JSON
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept="application/json,.json"
          onChange={handleImportFile}
          className="hidden"
        />
      </div>

      {fileMessage && (
        <p
          className={
            fileMessage.kind === 'error'
              ? 'text-red-600'
              : fileMessage.kind === 'warning'
                ? 'text-amber-600'
                : 'text-gray-600'
          }
        >
          {fileMessage.text}
        </p>
      )}

      {points.length === 4 && (
        <div className="flex flex-col gap-2 border border-gray-300 rounded-lg p-4 w-full max-w-105 items-center">
          <h3 className="text-lg font-semibold">Rzeczywiste współrzędne (m)</h3>
          {realWorldInputs.map(([x, y], i) => (
            <div key={i} className="flex flex-row items-center gap-3">
              <span className="w-6 text-sm text-gray-500">#{i + 1}</span>
              <label className="flex flex-col gap-1">
                X
                <input
                  type="number"
                  step="0.1"
                  value={x}
                  onChange={(e) => updateRealWorld(i, 0, e.target.value)}
                  className={inputClasses}
                />
              </label>
              <label className="flex flex-col gap-1">
                Y
                <input
                  type="number"
                  step="0.1"
                  value={y}
                  onChange={(e) => updateRealWorld(i, 1, e.target.value)}
                  className={inputClasses}
                />
              </label>
            </div>
          ))}
        </div>
      )}

      {error && <p className="text-red-600">❌ {error}</p>}

      <div className="flex flex-row gap-2">
        <button type="button" onClick={handleSubmit} disabled={!readyToSubmit} className={buttonClasses}>
          Zatwierdź kalibrację
        </button>
        <button type="button" onClick={onSkip} className={buttonClasses}>
          Pomiń kalibrację
        </button>
      </div>
    </div>
  );
}
