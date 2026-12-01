import { test } from "node:test";
import assert from "node:assert/strict";
import { presignUrl, s3Escape } from "./sigv4";

test("matches the presigned-URL example in the AWS SigV4 documentation", () => {
  const url = presignUrl(
    { accessKeyId: "AKIAIOSFODNN7EXAMPLE", secretAccessKey: "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", region: "us-east-1" },
    { method: "GET", host: "examplebucket.s3.amazonaws.com", path: "/test.txt", expiresSec: 86400, now: new Date("2013-05-24T00:00:00Z") },
  );
  assert.match(url, /X-Amz-Signature=aeeed9bbccd4d02ee5c0109b86d86835f995330da4c265957d157751f604d404$/);
  assert.ok(url.startsWith("https://examplebucket.s3.amazonaws.com/test.txt?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=AKIAIOSFODNN7EXAMPLE%2F20130524%2Fus-east-1%2Fs3%2Faws4_request&"));
  assert.ok(!url.includes("wJalrXUtnFEMI"));
});

test("escapes names the way S3 does", () => {
  assert.equal(s3Escape("org/case/IMG (1)*!'.jpg", true), "org/case/IMG%20%281%29%2A%21%27.jpg");
  assert.equal(s3Escape("café/a b"), "caf%C3%A9%2Fa%20b");
});
