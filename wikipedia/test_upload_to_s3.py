import io
import threading
import unittest
from unittest.mock import call, patch

import upload_to_s3


class UploadTests(unittest.TestCase):
    @patch("upload_to_s3.HfFileSystem")
    @patch("upload_to_s3.boto3.client")
    @patch("upload_to_s3.HfApi")
    def test_uploads_unique_parquet_files_concurrently(self, api, client, filesystem):
        api.return_value.list_repo_files.return_value = [
            "a.parquet", "b.parquet", "a.parquet", "readme.md"
        ]
        filesystem.return_value.open.side_effect = lambda *args: io.BytesIO(b"data")
        barrier = threading.Barrier(2)
        client.return_value.upload_fileobj.side_effect = lambda *args, **kwargs: barrier.wait(5)

        upload_to_s3.main()

        uploads = client.return_value.upload_fileobj.call_args_list
        self.assertEqual(len(uploads), 2)
        self.assertEqual(
            {call.args[2] for call in uploads},
            {f"{upload_to_s3.PREFIX}/a.parquet", f"{upload_to_s3.PREFIX}/b.parquet"},
        )
        self.assertTrue(all(not call.kwargs["Config"].use_threads for call in uploads))

    @patch("upload_to_s3.HfFileSystem")
    @patch("upload_to_s3.boto3.client")
    @patch("upload_to_s3.HfApi")
    def test_upload_failure_is_not_reported_as_success(self, api, client, filesystem):
        api.return_value.list_repo_files.return_value = ["a.parquet"]
        filesystem.return_value.open.return_value = io.BytesIO(b"data")
        client.return_value.upload_fileobj.side_effect = RuntimeError("upload failed")

        with patch("builtins.print") as output:
            with self.assertRaisesRegex(RuntimeError, "upload failed"):
                upload_to_s3.main()

        self.assertNotIn(call("Done", flush=True), output.call_args_list)


if __name__ == "__main__":
    unittest.main()
