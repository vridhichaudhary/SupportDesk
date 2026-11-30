import api from "./axiosInstance";

export async function signOut() {
  const refreshToken = localStorage.getItem("refresh_token");
  await api.post("/auth/logout", refreshToken ? { refresh_token: refreshToken } : {});
  localStorage.removeItem("token");
  localStorage.removeItem("refresh_token");
  localStorage.removeItem("user");
  delete api.defaults.headers.Authorization;
  window.location.assign("/login");
}
