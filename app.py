import chapters
from flask import Flask, request
from concurrent.futures import ProcessPoolExecutor

app = Flask(__name__)

executor = ProcessPoolExecutor()


@app.route("/generate_chapters", methods=["POST"])
def generate_chapters():
    filename = request.form.get("filename")
    if filename is None:
        return "Filename required", 400

    channel = request.form.get("channel")
    if channel is None:
        return "Channel required", 400

    remove_backup_file = request.form.get(
        "remove_backup_file", True, type=bool)

    generate_chapters_only = request.form.get(
        "generate_chapters_only", False, type=bool)

    executor.submit(chapters.generate, filename, channel, remove_backup_file=remove_backup_file,
                    generate_chapters_only=generate_chapters_only)

    return "Queued", 201
