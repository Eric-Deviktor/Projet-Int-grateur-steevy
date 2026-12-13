"""
export generate  --type readings|actions|alerts  [--from YYYY-MM-DD]  [--to YYYY-MM-DD]  [--save path.csv]
export list  [--json]
"""
import os
import auth
import config
import logger
import display


def cmd_generate(args) -> None:
    command = f'export generate --type {args.type}'
    if args.from_date:
        command += f' --from {args.from_date}'
    if args.to_date:
        command += f' --to {args.to_date}'
    if args.save:
        command += f' --save {args.save}'

    payload = {'export_type': args.type}
    filters = {}
    if args.from_date:
        filters['from'] = args.from_date
    if args.to_date:
        filters['to'] = args.to_date
    if filters:
        payload['filters'] = filters

    display.info(f'Generating {args.type} export…')
    try:
        resp = auth.request_with_auth(
            'POST', f'{config.API_URL}/api/exports/',
            json=payload, timeout=30,
        )
        resp.raise_for_status()

        content_type = resp.headers.get('Content-Type', '')
        if 'text/csv' in content_type or 'application/octet-stream' in content_type:
            _save_csv(resp.content, args.save, command)
            return

        data = resp.json()
        file_info = data.get('file_path') or data.get('id') or str(data)
        result = f'Export created: {file_info}'
        display.ok(result)
        logger.log(command, result)

        download_url = data.get('download_url')
        if args.save and download_url:
            dl = auth.request_with_auth('GET', download_url, timeout=30)
            dl.raise_for_status()
            _save_csv(dl.content, args.save, command)

    except Exception as exc:
        display.error_exit(str(exc), command, logger.log)


def _save_csv(content: bytes, path: str | None, command: str) -> None:
    if not path:
        print(content.decode('utf-8'))
        logger.log(command, 'CSV printed to stdout.')
        return

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(content)
    result = f'CSV saved to {path}'
    display.ok(result)
    logger.log(command, result)


def cmd_list(args) -> None:
    command = 'export list'
    try:
        resp = auth.request_with_auth('GET', f'{config.API_URL}/api/exports/', timeout=10)
        resp.raise_for_status()
        exports = resp.json()

        if not exports:
            print('No exports found.')
            logger.log(command, 'No exports found.')
            return

        if args.json:
            display.as_json(exports)
            logger.log(command, f'{len(exports)} export(s) listed (JSON).')
            return

        display.section('Past Exports')
        print(f'  {"ID":<38}  {"Type":<12}  Created at')
        display.sep(75)
        for e in exports:
            print(f'  {e["id"]:<38}  {e.get("export_type",""):<12}  {e.get("created_at","")}')

        result = f'{len(exports)} export(s) listed.'
        display.blank()
        print(result)
        logger.log(command, result)
    except Exception as exc:
        display.error_exit(str(exc), command, logger.log)


def register(subparsers):
    p = subparsers.add_parser('export', help='Generate or list CSV exports')
    sub = p.add_subparsers(dest='export_cmd', required=True)

    p_gen = sub.add_parser('generate', help='Generate a new CSV export')
    p_gen.add_argument('--type', required=True, choices=['readings', 'actions', 'alerts'],
                       dest='type')
    p_gen.add_argument('--from', dest='from_date', default=None, metavar='YYYY-MM-DD')
    p_gen.add_argument('--to',   dest='to_date',   default=None, metavar='YYYY-MM-DD')
    p_gen.add_argument('--save', default=None, metavar='FILE.csv')

    p_lst = sub.add_parser('list', help='List past exports')
    p_lst.add_argument('--json', action='store_true')


def dispatch(args):
    if args.export_cmd == 'generate':
        cmd_generate(args)
    elif args.export_cmd == 'list':
        cmd_list(args)
