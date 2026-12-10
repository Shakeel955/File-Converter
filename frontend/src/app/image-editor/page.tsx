import type { Metadata } from "next";
import { ImageEditor } from "@/components/editors/ImageEditor";
import { AdSlot } from "@/components/layout/AdSlot";

export const metadata: Metadata = {
  title: "Image Text Editor",
  description: "Add, move and style text on JPG, PNG, WEBP, GIF and BMP images, then export at the original size.",
};

export default function ImageEditorPage() {
  return (
    <div className="mx-auto w-full max-w-[1400px] px-4 pt-6 sm:px-6 sm:pt-8">
      <h1 className="text-2xl font-bold text-ink sm:text-3xl">Image Text Editor</h1>
      <p className="mt-1 text-muted">Add text overlays to your image. Edits happen in your browser; the original file is never changed.</p>
      <div className="mt-5">
        <ImageEditor />
      </div>
      <AdSlot placement="banner" className="mt-10" />
    </div>
  );
}
