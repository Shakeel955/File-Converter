import { Suspense } from "react";
import { ToolPage } from "@/components/converter/ToolPage";
import { AdSlot } from "@/components/layout/AdSlot";
import { PageShell } from "@/components/layout/PageShell";
import { ServiceStatus } from "@/components/ui";

async function ToolFromParams({ params }: { params: PageProps<"/convert/[tool]">["params"] }) {
  const { tool } = await params;
  // Only an opaque id; validity is decided against the live capability registry.
  const safe = /^[a-z0-9-]{1,40}$/.test(tool) ? tool : "unknown";
  return <ToolPage toolId={safe} />;
}

export default function ConvertToolPage({ params }: PageProps<"/convert/[tool]">) {
  return (
    <PageShell>
      <Suspense
        fallback={
          <div className="container-page pt-8">
            <ServiceStatus />
          </div>
        }
      >
        <ToolFromParams params={params} />
      </Suspense>
      <div className="container-page mt-10">
        <AdSlot placement="banner" />
      </div>
    </PageShell>
  );
}
