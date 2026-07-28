import sys
sys.path.insert(0, '.')
with open('gui.py', 'r', encoding='utf-8') as f:
    content = f.read()

marker = 'CONFIGURE_PREVIEW_JS = r"""'
start = content.index(marker) + len(marker)
end = content.index('"""', start)
js = content[start:end]

print(f'JS length: {len(js)} chars, {len(js.splitlines())} lines')
with open('debug_js.js', 'w', encoding='utf-8') as f:
    f.write(js)
print('Written to debug_js.js')
