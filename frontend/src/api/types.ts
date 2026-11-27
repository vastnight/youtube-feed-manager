import type { components } from "./schema";

type S = components["schemas"];
export type Channel = S["ChannelOut"];
export type Tag = S["TagOut"];
export type AuthStatus = S["AuthStatus"];
export type AppSettings = S["AppSettings"];
export type Job = S["JobOut"];
export type Video = S["VideoOut"];
export type VideoPage = S["VideoPage"];
