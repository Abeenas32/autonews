import { API_URL, apiHeaders } from "@/lib/api";
import { isSignedIn } from "@/lib/auth";

export const maxDuration = 180;

const fail = (status: number, detail: string) => Response.json({ detail }, { status });

/** Passes the answer stream on, so the API token never reaches the browser. */
export async function POST(request: Request): Promise<Response> {
  if (!(await isSignedIn()))
    return fail(401, "Your session has ended. Reload the page to sign in.");
  try {
    const response = await fetch(`${API_URL}/chat`, {
      method: "POST",
      headers: apiHeaders(true),
      body: await request.text(),
      cache: "no-store",
      signal: request.signal, // stop the model when the reader leaves
    });
    return new Response(response.body, {
      status: response.status,
      headers: {
        "Content-Type": response.headers.get("Content-Type") ?? "application/json",
        "Cache-Control": "no-store, no-transform",
      },
    });
  } catch {
    return fail(502, "The news API is not responding. Try again in a minute.");
  }
}
