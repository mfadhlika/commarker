import argparse

from .chapters import generate


def main():
    parser = argparse.ArgumentParser(
        prog='commarker',
        description='Generate commercial chapters for Indonesia TV Broadcast')
    parser.add_argument('filename')
    parser.add_argument('-c', '--channel', required=True)
    parser.add_argument('--delete-original', action='store_true')
    parser.add_argument('--embed-chapters', action='store_true')
    parser.add_argument('--debug', action='store_true')
    args = parser.parse_args()

    generate(args.filename, args.channel,
             args.delete_original, args.embed_chapters, args.debug)
