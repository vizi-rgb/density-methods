import type { Point } from '../types';

/** On-disk format for a perspective (homography) calibration. Shared
 * contract with `lib/core/helpers/homography_file.py` — keep in sync.
 * `camera_points` are in natural video pixel coordinates (the same space
 * submitted to the backend), `real_world_points` in meters; point i on the
 * camera frame corresponds to point i in the real world. */
export interface HomographyFile {
  version: 1;
  image_size: { width: number; height: number } | null;
  camera_points: Point[];
  real_world_points: Point[];
}

const POINT_COUNT = 4;

export function buildHomographyFile(
  cameraPoints: Point[],
  realWorldPoints: Point[],
  imageSize: { width: number; height: number } | null,
): HomographyFile {
  return {
    version: 1,
    image_size: imageSize,
    camera_points: cameraPoints.map(([x, y]) => [x, y]),
    real_world_points: realWorldPoints.map(([x, y]) => [x, y]),
  };
}

function isFiniteNumber(v: unknown): v is number {
  return typeof v === 'number' && Number.isFinite(v);
}

function parsePoints(value: unknown, field: string): Point[] {
  if (!Array.isArray(value) || value.length !== POINT_COUNT) {
    throw new Error(`Pole "${field}" musi zawierać dokładnie ${POINT_COUNT} punkty.`);
  }
  return value.map((p, i) => {
    if (!Array.isArray(p) || p.length !== 2 || !isFiniteNumber(p[0]) || !isFiniteNumber(p[1])) {
      throw new Error(`Punkt #${i + 1} w polu "${field}" musi być parą liczb [x, y].`);
    }
    return [p[0], p[1]] as Point;
  });
}

/** Parses and validates the text of a homography JSON file. Throws an
 * `Error` with a user-facing (Polish) message when the file is invalid. */
export function parseHomographyFile(text: string): HomographyFile {
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    throw new Error('Plik nie jest poprawnym JSON-em.');
  }
  if (typeof data !== 'object' || data === null) {
    throw new Error('Nieprawidłowy format pliku kalibracji.');
  }
  const obj = data as Record<string, unknown>;
  const cameraPoints = parsePoints(obj.camera_points, 'camera_points');
  const realWorldPoints = parsePoints(obj.real_world_points, 'real_world_points');

  let imageSize: HomographyFile['image_size'] = null;
  const size = obj.image_size as Record<string, unknown> | null | undefined;
  if (size && isFiniteNumber(size.width) && isFiniteNumber(size.height)) {
    imageSize = { width: size.width, height: size.height };
  }

  return buildHomographyFile(cameraPoints, realWorldPoints, imageSize);
}

export function downloadHomographyFile(file: HomographyFile, filename = 'homography.json'): void {
  const blob = new Blob([JSON.stringify(file, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
