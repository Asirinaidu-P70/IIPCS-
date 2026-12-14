import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

function getBackendBaseUrl(): string {
  const raw = process.env.IIPCS_API_URL || process.env.NEXT_PUBLIC_IIPCS_API_URL || "http://127.0.0.1:8000";
  return raw.replace(/\/+$/, "");
}

async function proxyRequest(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> }
): Promise<NextResponse> {
  const { path } = await context.params;
  const targetPath = `/api/${path.join("/")}${req.nextUrl.search}`;
  const targetUrl = `${getBackendBaseUrl()}${targetPath}`;

  const headers = new Headers();
  const contentType = req.headers.get("content-type");
  if (contentType) {
    headers.set("content-type", contentType);
  }

  const init: RequestInit = {
    method: req.method,
    headers,
    cache: "no-store",
  };

  if (req.method !== "GET" && req.method !== "HEAD") {
    const bodyBuf = await req.arrayBuffer();
    init.body = bodyBuf;
  }

  try {
    const upstream = await fetch(targetUrl, init);
    const respHeaders = new Headers();
    const upType = upstream.headers.get("content-type");
    if (upType) respHeaders.set("content-type", upType);
    const disposition = upstream.headers.get("content-disposition");
    if (disposition) respHeaders.set("content-disposition", disposition);

    const data = await upstream.arrayBuffer();
    return new NextResponse(data, {
      status: upstream.status,
      headers: respHeaders,
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : "Backend API unreachable";
    return NextResponse.json(
      { detail: `IIPCS API proxy error (${targetUrl}): ${message}` },
      { status: 502 }
    );
  }
}

export async function GET(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  return proxyRequest(req, context);
}

export async function POST(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  return proxyRequest(req, context);
}

export async function PATCH(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  return proxyRequest(req, context);
}

export async function DELETE(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  return proxyRequest(req, context);
}
