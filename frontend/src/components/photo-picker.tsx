"use client";

import { useEffect, useMemo, useRef, useState, type DragEvent, type PointerEvent as ReactPointerEvent } from "react";

import { Icon } from "./icons";
import { Alert, Button } from "./ui";

// The server keeps photos at most 800px square and refuses uploads over 2 MB.
// Cropping happens here, so a large phone photo becomes a small JPEG first.
const OUTPUT_SIZE = 800;
const MAX_SOURCE_BYTES = 15 * 1024 * 1024;
const TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_ZOOM = 4;

/**
 * Candidate photo: pick (or drop) an image, crop it to a square in an editor,
 * then hand the cropped JPEG to the parent, which uploads it on save.
 */
export function PhotoPicker({
  id,
  name,
  currentUrl,
  value,
  onChange,
  onRemoveCurrent,
  removing = false,
  label = "Candidate photo",
}: {
  id: string;
  name: string;
  /** The photo already saved for this candidate, if any. */
  currentUrl?: string | null;
  /** The cropped photo waiting to be uploaded. */
  value: File | null;
  onChange: (file: File | null) => void;
  onRemoveCurrent?: () => void;
  removing?: boolean;
  /** Heading when a photo is already saved. */
  label?: string;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [source, setSource] = useState<File | null>(null);
  const [editing, setEditing] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const preview = useObjectUrl(value);

  function pick(file: File | undefined | null) {
    setError(null);
    if (!file) return;
    if (!TYPES.includes(file.type)) return setError("Choose a JPEG, PNG or WebP image.");
    if (file.size > MAX_SOURCE_BYTES) return setError("That image is larger than 15 MB. Choose a smaller one.");
    setSource(file);
    setEditing(true);
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    pick(event.dataTransfer.files?.[0]);
  }

  const shown = preview ?? currentUrl ?? null;
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join("");

  return (
    <div>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
        className={`flex flex-col gap-4 rounded-3xl p-4 transition-colors sm:flex-row sm:items-center ${
          dragging
            ? "bg-brand-50 shadow-[inset_0_0_0_2px_var(--color-brand-500)]"
            : "bg-surface shadow-[inset_0_0_0_1.5px_color-mix(in_srgb,var(--color-neutral-950)_10%,transparent)]"
        }`}
      >
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          className="group relative grid size-24 shrink-0 place-items-center self-center overflow-hidden rounded-full bg-neutral-100 text-neutral-500 sm:self-auto"
          aria-label={shown ? "Change photo" : "Upload photo"}
        >
          {shown ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={shown} alt="" className="size-full object-cover" />
          ) : (
            <span className="flex flex-col items-center gap-1">
              <Icon name="camera" className="size-7" />
              {initials && <span className="text-xs font-medium">{initials}</span>}
            </span>
          )}
          <span className="absolute inset-0 grid place-items-center bg-neutral-950/45 text-white opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100">
            <Icon name="camera" className="size-6" />
          </span>
        </button>

        <div className="min-w-0 flex-1 text-center sm:text-left">
          <p className="font-medium text-neutral-950">
            {value ? "New photo ready" : currentUrl ? label : "Add a photo (optional)"}
          </p>
          <p className="mt-0.5 text-[0.8125rem] text-neutral-600">
            {value
              ? "It is uploaded when you save the candidate."
              : "Drag an image here or choose one. You can crop it before it is saved. JPEG, PNG or WebP."}
          </p>
          <div className="mt-3 flex flex-wrap justify-center gap-2 sm:justify-start">
            <Button type="button" variant="secondary" className="min-h-10 sm:min-h-9" onClick={() => inputRef.current?.click()}>
              <Icon name="image" className="size-4" />
              {shown ? "Choose another" : "Choose photo"}
            </Button>
            {value && source && (
              <Button type="button" variant="ghost" className="min-h-10 sm:min-h-9" onClick={() => setEditing(true)}>
                Adjust crop
              </Button>
            )}
            {value && (
              <Button
                type="button"
                variant="ghost"
                className="min-h-10 sm:min-h-9"
                onClick={() => {
                  onChange(null);
                  setSource(null);
                }}
              >
                Undo
              </Button>
            )}
            {!value && currentUrl && onRemoveCurrent && (
              <Button type="button" variant="ghost" className="min-h-10 sm:min-h-9" loading={removing} onClick={onRemoveCurrent}>
                Remove photo
              </Button>
            )}
          </div>
        </div>
        <input
          ref={inputRef}
          id={id}
          type="file"
          accept={TYPES.join(",")}
          className="sr-only"
          tabIndex={-1}
          onChange={(e) => {
            pick(e.target.files?.[0]);
            e.target.value = ""; // choosing the same file again still triggers a change
          }}
        />
      </div>
      {error && (
        <div className="mt-2">
          <Alert tone="error">{error}</Alert>
        </div>
      )}
      {editing && source && (
        <CropDialog
          file={source}
          onCancel={() => setEditing(false)}
          onDone={(file) => {
            setEditing(false);
            onChange(file);
          }}
        />
      )}
    </div>
  );
}

function useObjectUrl(file: File | Blob | null): string | null {
  // Not revoked on cleanup: React's dev double-run of effects would revoke a URL
  // still in use. A few photo URLs per editing session are released with the page.
  return useMemo(() => (file ? URL.createObjectURL(file) : null), [file]);
}

type Offset = { x: number; y: number };

/** Square crop with a round guide: drag to move, slider or wheel to zoom, rotate in 90° steps. */
function CropDialog({ file, onCancel, onDone }: { file: File; onCancel: () => void; onDone: (file: File) => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const frameRef = useRef<HTMLDivElement>(null);
  const url = useObjectUrl(file);
  const [image, setImage] = useState<HTMLImageElement | null>(null);
  const [failed, setFailed] = useState(false);
  const [frame, setFrame] = useState(0);
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState(0);
  const [offset, setOffset] = useState<Offset>({ x: 0, y: 0 });
  const [saving, setSaving] = useState(false);
  const drag = useRef<{ pointer: number; start: Offset; origin: Offset } | null>(null);

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  useEffect(() => {
    if (!url) return;
    const img = new Image();
    img.onload = () => setImage(img);
    img.onerror = () => setFailed(true);
    img.src = url;
  }, [url]);

  useEffect(() => {
    const el = frameRef.current;
    if (!el) return;
    const measure = () => setFrame(el.getBoundingClientRect().width);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // Size of the image as drawn (before rotation) so it always covers the frame.
  const turned = rotation % 180 !== 0;
  // (w and h are the image's own size; when turned, its width runs vertically.)
  const w = image?.naturalWidth ?? 1;
  const h = image?.naturalHeight ?? 1;
  const cover = frame / Math.min(turned ? h : w, turned ? w : h);
  const scale = cover * zoom;

  function clamp(next: Offset, s = scale, rot = rotation): Offset {
    const t = rot % 180 !== 0;
    const maxX = Math.max(0, ((t ? h : w) * s - frame) / 2);
    const maxY = Math.max(0, ((t ? w : h) * s - frame) / 2);
    return { x: Math.min(maxX, Math.max(-maxX, next.x)), y: Math.min(maxY, Math.max(-maxY, next.y)) };
  }

  function setZoomTo(value: number) {
    const z = Math.min(MAX_ZOOM, Math.max(1, value));
    setZoom(z);
    setOffset((o) => clamp(o, cover * z));
  }

  function rotate() {
    const next = (rotation + 90) % 360;
    setRotation(next);
    // The image turns about its own centre, so only the limits change.
    setOffset((o) => clamp(o, scale, next));
  }

  function down(event: ReactPointerEvent) {
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { pointer: event.pointerId, start: { x: event.clientX, y: event.clientY }, origin: offset };
  }
  function move(event: ReactPointerEvent) {
    const d = drag.current;
    if (!d || d.pointer !== event.pointerId) return;
    setOffset(clamp({ x: d.origin.x + event.clientX - d.start.x, y: d.origin.y + event.clientY - d.start.y }));
  }
  function up() {
    drag.current = null;
  }

  async function save() {
    if (!image || !frame) return;
    setSaving(true);
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = OUTPUT_SIZE;
    const ctx = canvas.getContext("2d")!;
    const ratio = OUTPUT_SIZE / frame;
    ctx.fillStyle = "#ffffff"; // transparent PNGs get a white background in JPEG
    ctx.fillRect(0, 0, OUTPUT_SIZE, OUTPUT_SIZE);
    ctx.imageSmoothingQuality = "high";
    ctx.translate(OUTPUT_SIZE / 2 + offset.x * ratio, OUTPUT_SIZE / 2 + offset.y * ratio);
    ctx.rotate((rotation * Math.PI) / 180);
    const dw = w * scale * ratio;
    const dh = h * scale * ratio;
    ctx.drawImage(image, -dw / 2, -dh / 2, dw, dh);
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
    setSaving(false);
    if (!blob) return setFailed(true);
    const base = file.name.replace(/\.[^.]+$/, "") || "photo";
    onDone(new File([blob], `${base}.jpg`, { type: "image/jpeg" }));
  }

  return (
    <dialog
      ref={dialogRef}
      onClose={onCancel}
      className="m-auto w-[min(26rem,calc(100%-1.5rem))] rounded-3xl bg-surface p-0 shadow-float backdrop:bg-neutral-950/60"
      aria-labelledby="crop-title"
    >
      <div className="space-y-4 p-4 sm:p-5">
        <div>
          <h2 id="crop-title" className="text-lg font-medium text-neutral-950">
            Crop photo
          </h2>
          <p className="text-[0.8125rem] text-neutral-600">Drag to position the face inside the circle. Zoom with the slider.</p>
        </div>

        <div
          ref={frameRef}
          onPointerDown={down}
          onPointerMove={move}
          onPointerUp={up}
          onPointerCancel={up}
          onWheel={(e) => setZoomTo(zoom - e.deltaY * 0.002)}
          className="relative aspect-square w-full cursor-grab touch-none overflow-hidden rounded-2xl bg-neutral-900 select-none active:cursor-grabbing"
        >
          {image && url && frame > 0 && (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={url}
              alt=""
              draggable={false}
              className="pointer-events-none absolute top-1/2 left-1/2 max-w-none"
              style={{
                width: w * scale,
                height: h * scale,
                transform: `translate(-50%, -50%) translate(${offset.x}px, ${offset.y}px) rotate(${rotation}deg)`,
              }}
            />
          )}
          {/* Round guide: the area outside the circle is dimmed. The saved photo is the full square. */}
          <div
            aria-hidden
            className="pointer-events-none absolute inset-0 rounded-full shadow-[0_0_0_999px_rgb(0_0_0/0.45)] ring-2 ring-white/80"
          />
          <div aria-hidden className="pointer-events-none absolute inset-0 grid grid-cols-3 grid-rows-3">
            {Array.from({ length: 9 }).map((_, i) => (
              <span key={i} className="border-white/15 [&:not(:nth-child(3n))]:border-r [&:nth-child(-n+6)]:border-b" />
            ))}
          </div>
          {!image && !failed && <p className="absolute inset-0 grid place-items-center text-sm text-white/70">Loading…</p>}
          {failed && <p className="absolute inset-0 grid place-items-center px-6 text-center text-sm text-white">This image could not be read.</p>}
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setZoomTo(zoom - 0.25)}
            className="grid size-10 shrink-0 place-items-center rounded-full text-neutral-700 hover:bg-neutral-100"
            aria-label="Zoom out"
          >
            <Icon name="minus" className="size-4" />
          </button>
          <input
            type="range"
            min={1}
            max={MAX_ZOOM}
            step={0.01}
            value={zoom}
            onChange={(e) => setZoomTo(Number(e.target.value))}
            className="h-10 w-full accent-brand-500"
            aria-label="Zoom"
          />
          <button
            type="button"
            onClick={() => setZoomTo(zoom + 0.25)}
            className="grid size-10 shrink-0 place-items-center rounded-full text-neutral-700 hover:bg-neutral-100"
            aria-label="Zoom in"
          >
            <Icon name="plus" className="size-4" />
          </button>
          <button
            type="button"
            onClick={rotate}
            className="grid size-10 shrink-0 place-items-center rounded-full text-neutral-700 hover:bg-neutral-100"
            aria-label="Rotate 90 degrees"
          >
            <Icon name="rotate" className="size-[18px]" />
          </button>
        </div>

        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="secondary" onClick={onCancel} disabled={saving}>
            Cancel
          </Button>
          <Button type="button" onClick={save} loading={saving} disabled={!image || failed}>
            Use this photo
          </Button>
        </div>
      </div>
    </dialog>
  );
}
