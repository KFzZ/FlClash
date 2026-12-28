"""Compile one private VLESS item. Never expose PyYAML exceptions to the log."""
import base64
import json
import os
import re
import uuid
from pathlib import Path

import yaml

from patch import check

ASSET = Path('assets/data/fw.yaml')
GROUP = 'FwRoute'
HYBRID = 'support-x25519mlkem768'
RULES = ['GEOSITE,cn,DIRECT', 'GEOSITE,geolocation-!cn,FwRoute',
         'GEOIP,CN,DIRECT', 'MATCH,FwRoute']


class Loader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        check(not self.check_event(yaml.AliasEvent), 'FW_PROXIES: aliases are not supported')
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        data = {}
        for k, v in node.value:
            key = self.construct_object(k, deep=True)
            check(isinstance(key, str) and key not in data, 'FW_PROXIES: invalid or duplicate key')
            if key in ('short-id', 'public-key', 'name', 'uuid', 'servername', 'server'):
                check(isinstance(v, yaml.ScalarNode) and v.tag != 'tag:yaml.org,2002:null',
                      'FW_PROXIES: expected a string')
                data[key] = v.value  # retain leading zeroes in unquoted hexadecimal IDs
            else:
                data[key] = self.construct_object(v, deep=True)
        return data


def validate(p):
    check(isinstance(p, dict), 'FW_PROXIES: expected a proxy mapping')
    for key in ('name', 'server', 'servername', 'uuid', 'client-fingerprint'):
        value = p.get(key)
        check(isinstance(value, str) and value.strip() and value == value.strip()
              and value.isprintable(), f'FW_PROXIES: missing or invalid {key}')
    check(p['name'].upper() not in ('DIRECT', 'REJECT', 'REJECT-DROP', 'PASS', 'GLOBAL', 'FWROUTE')
          and ',' not in p['name'], 'FW_PROXIES: reserved or invalid node name')
    check(all(not re.search(r'[\s/]', p[k]) for k in ('server', 'servername')),
          'FW_PROXIES: invalid server or servername')
    check(type(p.get('port')) is int and 0 < p['port'] <= 65535, 'FW_PROXIES: invalid port')
    check(p.get('type') == 'vless' and p.get('network') == 'tcp' and p.get('tls') is True
          and p.get('flow') == 'xtls-rprx-vision' and p.get('udp') is True,
          'FW_PROXIES: FW needs vless/tcp, tls: true, xtls-rprx-vision and udp: true')
    check(str(uuid.UUID(p['uuid'])) == p['uuid'].lower(), 'FW_PROXIES: invalid UUID')
    r = p.get('reality-opts')
    check(isinstance(r, dict) and HYBRID not in p, 'FW_PROXIES: expected reality-opts mapping')
    key = r.get('public-key', '')
    check(re.fullmatch('[A-Za-z0-9_-]{43}', key) and
          len(base64.urlsafe_b64decode(key + '=')) == 32, 'FW_PROXIES: invalid Reality public-key')
    check('short-id' in r and re.fullmatch('(?:[0-9a-fA-F]{2}){0,8}', r['short-id']),
          'FW_PROXIES: invalid Reality short-id')
    check(HYBRID not in r or type(r[HYBRID]) is bool, 'FW_PROXIES: expected boolean hybrid flag')


def compile_config(raw, fallback=''):
    check(raw and raw.strip(), 'Missing required Actions secret FW_PROXIES')
    item = yaml.load(raw, Loader=Loader)
    if isinstance(item, dict) and 'proxies' in item:
        item = item['proxies']
    elif isinstance(item, dict):
        item = [item]
    check(isinstance(item, list) and len(item) == 1 and isinstance(item[0], dict),
          'FW_PROXIES: expected exactly one proxy item')
    p = item[0]
    if isinstance(p.get('port'), str) and p['port'].isdecimal():
        p['port'] = int(p['port'])
    r = p.get('reality-opts')
    check(isinstance(r, dict), 'FW_PROXIES: missing reality-opts')
    if HYBRID in p:
        check(HYBRID not in r, 'FW_PROXIES: conflicting hybrid settings')
        r[HYBRID] = p.pop(HYBRID)
        print('Concord reads support-x25519mlkem768 inside reality-opts; mapped the top-level field.')
    validate(p)
    check(fallback in ('', 'preserve', 'false'), 'FW_REALITY_HYBRID must be preserve or false')
    if fallback == 'false':
        print('Explicit FW_REALITY_HYBRID=false override applied')
        r[HYBRID] = False
    return {'mode': 'rule', 'proxies': item, 'proxy-groups': [
        {'name': GROUP, 'type': 'select', 'proxies': [p['name']]}], 'rules': RULES.copy()}


def verify(raw):
    data = yaml.safe_load(raw)
    check(data['mode'] == 'rule' and data['rules'] == RULES, 'FW: routing order or mode changed')
    node, = data['proxies']
    validate(node)
    check(data['proxy-groups'] == [{'name': GROUP, 'type': 'select', 'proxies': [node['name']]}],
          'FW: missing FwRoute group or incorrect member')
    return data


def concord_contract():
    root = Path('concord/crates')
    for path, terms in {
        'config/src/proxy/parse.rs': ['parse_vless', '"flow"', '"servername"', '"network"', '"tls"'],
        'config/src/proxy/parse/tls.rs': ['"reality-opts"', '"short-id"', '"public-key"',
                                          '"client-fingerprint"', HYBRID],
        'proxy/src/tlsmap.rs': ['reality.public_key', 'reality.short_id', 'reality.support_x25519_mlkem768'],
        'proxy/src/vless/mod.rs': ['opts.flow', 'FLOW_VISION', 'def.common.udp', 'VlessUdpMode'],
        'proxy/src/vless/stream.rs': ['"xtls-rprx-vision"'],
        'config/src/rule.rs': ['"GEOSITE"', '"GEOIP"', '"MATCH"'],
    }.items():
        source = (root / path).read_text()
        check(all(term in source for term in terms), f'Review changed Concord API: {path}')
    for name in ('GEOIP.metadb', 'GEOSITE.dat'):
        check((ASSET.parent / name).stat().st_size > 0, f'Missing {name}')
    sites = (ASSET.parent / 'GEOSITE.dat').read_bytes().lower()
    check(b'geolocation-!cn' in sites and b'\x0a\x02cn' in sites, 'Required GEOSITE categories missing')


def main():
    os.umask(0o077)
    config = compile_config(os.environ.pop('FW_PROXIES', ''), os.getenv('FW_REALITY_HYBRID', ''))
    concord_contract()
    raw = yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=4096)
    check(verify(raw) == config, 'FW: YAML round trip changed fields')
    with ASSET.open('x') as out:
        out.write(raw)
    print('FW: checked one node, FwRoute, ordered rules, databases and pinned Concord source contracts')


if __name__ == '__main__':
    try:
        main()
    except Exception:
        raise SystemExit('FW_PROXIES invalid YAML, UUID or Reality fields, or upstream layout changed; values withheld') from None
