"use client";

import { useEffect, useId, useRef, useState } from "react";
import { CloudUpload, FolderOpen, FolderUp } from "lucide-react";

export interface PickedFile {
  file: File;
  path?: string;
}

export function Dropzone({
  onFiles,
  accept,
  multiple = true,
  allowFolder = false,
  hint,
  compact = false,
  disabled = false,
  title = "Drag & drop your files here",
  buttonLabel = "Choose Files",
}: {
  onFiles: (files: PickedFile[]) => void;
  accept?: string;
  multiple?: boolean;
  allowFolder?: boolean;
  hint?: React.ReactNode;
  compact?: boolean;
  disabled?: boolean;
  title?: string;
  buttonLabel?: string;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const folderRef = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const hintId = useId();

  useEffect(() => {
    // `webkitdirectory` is not in React's typings; set it imperatively.
    folderRef.current?.setAttribute("webkitdirectory", "");
  }, []);

  const emit = (list: FileList | null, folder = false) => {
    if (!list || list.length === 0) return;
    const files = Array.from(list).map((f) => ({
      file: f,
      path: folder && f.webkitRelativePath ? f.webkitRelativePath : undefined,
    }));
    onFiles(files);
  };

  return (
    <div
      onDragEnter={(e) => {
        e.preventDefault();
        if (!disabled) setOver(true);
      }}
      onDragOver={(e) => {
        e.preventDefault();
        e.dataTransfer.dropEffect = disabled ? "none" : "copy";
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node)) setOver(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        if (!disabled) emit(e.dataTransfer.files);
      }}
      className={`relative rounded-2xl border-2 border-dashed text-center transition ${
        over ? "border-brand-600 bg-brand-50" : "border-brand-200 bg-gradient-to-b from-surface to-brand-50/60"
      } ${compact ? "px-4 py-5" : "px-4 py-10 sm:py-14"} ${disabled ? "opacity-60" : ""}`}
    >
      {!compact && (
        <span className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-600 text-white shadow-[var(--shadow-lift)]">
          <CloudUpload className="h-7 w-7" aria-hidden="true" />
        </span>
      )}
      {!compact && <p className="text-lg font-semibold text-ink">{title}</p>}
      {!compact && <p className="mt-1 text-sm text-muted">or</p>}
      <div className={`flex flex-wrap items-center justify-center gap-2 ${compact ? "" : "mt-3"}`}>
        <button
          type="button"
          className="btn-primary px-6 py-3 text-base"
          onClick={() => inputRef.current?.click()}
          disabled={disabled}
          aria-describedby={hint ? hintId : undefined}
        >
          <FolderOpen className="h-5 w-5" aria-hidden="true" />
          {compact ? "Add more files" : buttonLabel}
        </button>
        {allowFolder && (
          <button
            type="button"
            className="btn-secondary px-5 py-3 text-base"
            onClick={() => folderRef.current?.click()}
            disabled={disabled}
          >
            <FolderUp className="h-5 w-5" aria-hidden="true" />
            Choose folder
          </button>
        )}
      </div>
      {hint && (
        <p id={hintId} className="mt-3 text-xs text-muted">
          {hint}
        </p>
      )}
      <input
        ref={inputRef}
        type="file"
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        accept={accept}
        multiple={multiple}
        onChange={(e) => {
          emit(e.target.files);
          e.target.value = "";
        }}
      />
      {allowFolder && (
        <input
          ref={folderRef}
          type="file"
          className="sr-only"
          tabIndex={-1}
          aria-hidden="true"
          multiple
          onChange={(e) => {
            emit(e.target.files, true);
            e.target.value = "";
          }}
        />
      )}
    </div>
  );
}
