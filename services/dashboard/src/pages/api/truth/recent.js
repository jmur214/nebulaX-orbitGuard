// Server-side proxy to the core API's ground-truth stream (GET /truth/recent).
//
// The ground-truth token lives only in the Next.js server environment
// (GROUND_TRUTH_TOKEN) and is attached here, so it is never shipped to the
// browser. Used by the red-team view (red sees its own actions) and the
// director/fusion view. Per-role access control on the dashboard itself
// arrives with the role dashboards (docs/VISION.md build step 4).

const UPSTREAM = process.env.CORE_API_INTERNAL || 'http://localhost:8000';

export default async function handler(req, res) {
    if (req.method !== 'GET') {
        res.setHeader('Allow', 'GET');
        return res.status(405).json({ detail: 'Method not allowed' });
    }
    const token = process.env.GROUND_TRUTH_TOKEN;
    if (!token) {
        return res.status(503).json({ detail: 'GROUND_TRUTH_TOKEN not set on the dashboard server' });
    }
    const limit = Math.min(Math.max(parseInt(req.query.limit, 10) || 50, 1), 1000);
    try {
        const upstream = await fetch(`${UPSTREAM}/truth/recent?limit=${limit}`, {
            headers: { 'X-Truth-Token': token },
        });
        const body = await upstream.json();
        return res.status(upstream.status).json(body);
    } catch (err) {
        return res.status(502).json({ detail: `Core API unreachable: ${err.message}` });
    }
}
