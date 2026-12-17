import asyncio
import httpx


async def test_end_to_end():
    print("Testing JobScout Multi-Portal Backend & Persistent DB Pipeline...")

    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", timeout=20.0) as client:
        hz = await client.get("/healthz")
        rz = await client.get("/readyz")
        print(f"1. Health: {hz.status_code} -> {hz.json()} | Ready: {rz.status_code} -> {rz.json()}")
        assert hz.status_code == 200 and rz.status_code == 200

        auth_resp = await client.post("/api/auth/demo")
        assert auth_resp.status_code == 200
        headers = {"Authorization": f"Bearer {auth_resp.json()['access_token']}"}

        portals_resp = await client.get("/api/jobs/portals")
        print(f"2. Registered Portals ({len(portals_resp.json())}): {[p['portal_id'] for p in portals_resp.json()]}")
        assert portals_resp.status_code == 200

        sectors_resp = await client.get("/api/jobs/sectors")
        print(f"3. Supported Sectors ({len(sectors_resp.json())}): {[s['name'] for s in sectors_resp.json()]}")
        assert sectors_resp.status_code == 200

        prefs = {
            "target_roles": ["Software Engineer", "Backend Developer"],
            "sector": "Software & IT",
            "exclude_seen": False,
            "preferred_locations": ["Remote", "Bangalore"],
            "remote_allowed": True,
            "skills": ["Python", "TypeScript", "React"],
            "employment_type": "Any",
        }
        search_resp = await client.post("/api/search", headers=headers, json=prefs)
        print(f"4. Search Dispatched: {search_resp.status_code} -> {search_resp.json()}")
        assert search_resp.status_code == 200
        search_id = search_resp.json()["search_id"]

        data = {}
        status = "pending"
        for _ in range(45):
            await asyncio.sleep(1.0)
            status_resp = await client.get(f"/api/search/{search_id}", headers=headers)
            data = status_resp.json()
            status = data.get("status")
            print(f"   Status: [{status}] - Step {data.get('step_index')}/7: {data.get('current_step')}")
            if status in ["completed", "failed"]:
                break

        assert status == "completed", f"Search did not complete: {data.get('error')}"
        jobs = data.get("jobs", [])
        print(f"\n5. Completed! Ranked {len(jobs)} jobs ({data.get('new_jobs_count')} new in DB)")

        persisted_resp = await client.get("/api/jobs?limit=10", headers=headers)
        print(f"6. Persisted DB total jobs: {persisted_resp.json()['total']}")
        assert persisted_resp.json()["total"] >= len(jobs)


if __name__ == "__main__":
    asyncio.run(test_end_to_end())
