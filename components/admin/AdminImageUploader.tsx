"use client";

import * as React from "react";
import { Upload } from "lucide-react";
import { Button } from "@/components/ui";
import { UPLOAD_CONFIG } from "@/lib/config/commerce";

export interface AdminImageUploaderProps {
  folder: "products" | "banners" | "categories";
  onUploaded: (url: string) => void;
}

export function AdminImageUploader({
  folder,
  onUploaded,
}: AdminImageUploaderProps) {
  const inputRef = React.useRef<HTMLInputElement>(null);
  const [isUploading, setIsUploading] = React.useState(false);
  const [error, setError] = React.useState("");
  const [successMsg, setSuccessMsg] = React.useState("");

  const handleFileChange = async (
    event: React.ChangeEvent<HTMLInputElement>
  ) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setError("");
    setSuccessMsg("");

    if (
      !(UPLOAD_CONFIG.allowedMimeTypes as readonly string[]).includes(
        file.type.toLowerCase()
      )
    ) {
      setError("Only JPEG, PNG, or WebP images are allowed.");
      return;
    }

    if (file.size > UPLOAD_CONFIG.maxFileSizeBytes) {
      setError("Image file must be 5 MB or smaller.");
      return;
    }

    setIsUploading(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("folder", folder);

      const res = await fetch("/api/admin/upload", {
        method: "POST",
        body: formData,
      });
      const json = (await res.json()) as {
        ok?: boolean;
        url?: string;
        error?: string;
      };

      if (!res.ok || !json.url) {
        setError(json.error ?? "Upload failed.");
        return;
      }

      onUploaded(json.url);
      setSuccessMsg("Uploaded safely to Supabase Storage.");
    } catch {
      setError("Upload request failed.");
    } finally {
      setIsUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  return (
    <div className="flex flex-col gap-1.5">
      <input
        ref={inputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        onChange={(e) => void handleFileChange(e)}
        className="sr-only"
      />
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          variant="secondary"
          size="sm"
          isLoading={isUploading}
          onClick={() => inputRef.current?.click()}
          leftIcon={<Upload className="h-3.5 w-3.5" />}
        >
          Upload to Supabase Storage (JPEG/PNG/WebP · Max 5 MB)
        </Button>
      </div>
      {error && <p className="text-xs text-error">{error}</p>}
      {successMsg && <p className="text-xs text-success">{successMsg}</p>}
    </div>
  );
}
