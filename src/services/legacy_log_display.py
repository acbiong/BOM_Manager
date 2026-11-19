"""Reduce provable legacy revision churn for display; never rewrite audit rows."""
import re

def optimize(records,materials):
    identities={m['base_code']+m['version']:m for m in materials}
    def identity(label):return identities.get(label.partition(' ')[0])
    def parse(row):
        lines=(row.get('detail') or '').splitlines()
        if len(lines)<4 or not lines[0].startswith('父项：') or not lines[1].startswith('物料：'):return None
        return lines[0][3:],lines[1][3:],lines[2],lines[3:]
    def values(lines):
        text='；'.join(lines)
        pairs=re.findall(r'(数量|单位|备注)：([^；\n]*)',text)
        return {k:v for k,v in pairs}
    groups=[]
    for record in records:
        row=dict(record);key=str(row.get('changed_at',''))[:19] if row['object_type']=='bom' else None
        if key is not None and groups and groups[-1][0]==key:groups[-1][1].append(row)
        else:groups.append((key,[row]))
    state={};result=[];seen_bom=False
    for stamp,batch in groups:
        removed={};added={};parsed={};skip=set();replacements={}
        for i,row in enumerate(batch):
            p=parse(row)
            if not p:continue
            parsed[i]=p
            if p[3][0].startswith('删除物料'):removed.setdefault(p[:3],[]).append(i)
            if p[3][0].startswith('新增物料'):added.setdefault(p[:3],[]).append(i)
        mapping={}
        for key,indices in removed.items():
            old=identity(key[1])
            if old is None or len(indices)!=1:continue
            candidates=[k for k,v in added.items() if len(v)==1 and k[0]==key[0] and k[2]==key[2] and identity(k[1]) is not None and identity(k[1])['base_code']==old['base_code'] and k[1]!=key[1]]
            if len(candidates)!=1:continue
            target=candidates[0];i=indices[0];j=added[target][0]
            mapping[key[1]]=target[1]
            # Only fold the relationship itself when its full attributes can be
            # reconstructed. Incomplete old logs remain visible.
            oldstate=state.get(key);newstate=values(parsed[j][3])
            if oldstate==newstate and oldstate is not None and len(parsed[i][3])==len(parsed[j][3])==1:
                skip.add(i);r=dict(batch[j]);r['detail']='\n'.join(['父项：'+target[0],'物料：'+target[1],target[2],'物料版本更新：'+key[1]+' → '+target[1]])
                replacements[j]=r
        for key,indices in removed.items():
            target=(mapping.get(key[0],key[0]),key[1],key[2])
            if target==key or len(indices)!=1 or len(added.get(target,[]))!=1:continue
            i=indices[0];j=added[target][0]
            if state.get(key) is not None and state[key]==values(parsed[j][3]) and len(parsed[i][3])==len(parsed[j][3])==1:
                skip.update((i,j))
        summarize=(stamp is not None and not seen_bom and len(parsed)==len(batch) and len(added)==len(batch) and not removed)
        if stamp is not None:seen_bom=True
        if summarize:
            parents={p[0] for p in parsed.values()};children={p[1] for p in parsed.values()};roots=parents-children
            summarize=len(roots)==1
        if summarize:
            root=next(iter(roots));r=dict(batch[0]);r.update(action='create',detail=f'新创建BOM，包含{len(batch)}个物料',material_code=root.partition(' ')[0],material_name=root.partition(' ')[2])
            result.append(r)
        for i,row in enumerate(batch):
            p=parsed.get(i)
            if p:
                if p[3][0].startswith('新增物料'):state[p[:3]]=values(p[3])
                elif p[3][0].startswith('删除物料'):state.pop(p[:3],None)
                else:
                    # Do not guess previous values after an unsupported mutation.
                    state.pop(p[:3],None)
            if not summarize and i not in skip:result.append(replacements.get(i,row))
    return result
