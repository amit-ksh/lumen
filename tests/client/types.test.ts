import { BrowserApi } from "../../apps/web/src/lib/api/client.ts";

export function typeContract(api: BrowserApi) {
  void api.request("monitoring_summary_api_v1_dashboard_summary_get", {});
  void api.request("observed_peers_api_v1_devices__device_id__peers_get", {
    path: { device_id: "id" },
    query: { observed_from: "2026-11-06T00:00:00Z" },
  });
  // @ts-expect-error Observed peers require an explicit owned device parent.
  void api.request("observed_peers_api_v1_devices__device_id__peers_get", {});
  void api.request("alert_incidents_api_v1_alerts__alert_id__incidents_get", {
    path: { alert_id: "id" },
    query: { kind: "sensor" },
  });
  void api.request(
    "alert_incidents_api_v1_alerts__alert_id__incidents_get",
    // @ts-expect-error Equal UUIDs require an explicit typed alert namespace.
    { path: { alert_id: "id" } },
  );
  void api.request("events_api_v1_events_get", {
    query: { origin_port: 0, responder_port: 65535 },
  });
  void api.request("devices_api_v1_devices_get", { query: { limit: 10 } });
  // @ts-expect-error Machine bearer operations cannot be called by the browser client.
  void api.request("heartbeat_api_v1_sensor_heartbeat_post", {});
  // @ts-expect-error Source registration also requires machine bearer authority.
  void api.request("register_api_v1_sensor_source_sessions_post", {});
  // @ts-expect-error Ingestion is a machine bearer operation.
  void api.request("connections_api_v1_ingest_zeek_connections_post", {});
  void api.request(
    // @ts-expect-error Completion requires machine bearer authority.
    "complete_api_v1_sensor_source_sessions__source_id__complete_post",
    {},
  );
  void api.request(
    // @ts-expect-error Completion receipts also require machine bearer authority.
    "completion_api_v1_sensor_source_sessions__source_id__completion_get",
    {},
  );
  // @ts-expect-error Login requires its typed body.
  void api.request("login_route_api_v1_auth_login_post", {});
  // @ts-expect-error Read-only operations do not accept mutation bodies.
  void api.request("me_api_v1_auth_me_get", { body: {} });
  void api.request("devices_api_v1_devices_get", {
    query: {
      // @ts-expect-error Tenant authority cannot be injected into query parameters.
      tenant_id: "untrusted",
    },
  });
  void api.request("update_user_api_v1_users__user_id__patch", {
    path: { user_id: "id" },
    body: {
      // @ts-expect-error Version must be an integer.
      version: "1",
      // @ts-expect-error Role is part of the generated contract.
      role: "owner",
    },
  });
  // @ts-expect-error Required nested resource IDs cannot be omitted.
  void api.request("device_detail_api_v1_devices__device_id__get", {});
  void api.request("users_api_v1_users_get", {}).then((page) => {
    const allowed: "admin" | "analyst" | "viewer" = page.items[0].role;
    void allowed;
    // @ts-expect-error Sensitive server credential fields are absent from response types.
    void page.items[0].password_hash;
  });
}
