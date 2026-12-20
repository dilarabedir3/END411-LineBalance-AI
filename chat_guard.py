"""Deterministic gate: Gemini cannot commit new takt parameters.

Only the explicit Streamlit form calls the real takt tool. Other original
tools retain their signatures and mathematical logic.
"""
from copy import deepcopy
from functools import wraps
import json

LOAD_TOOLS = {"arac_piezo_yukle", "arac_scholl_hatti_yukle",
              "arac_excelden_hat_yukle", "arac_hat_tanimla"}
READ_TOOLS = {"arac_hat_bilgisi", "arac_grafik_ciz"}

def state_token(a):
    fields = ("hat_rev", "ad", "birim", "sureler", "onculler", "is_adlari",
              "net_calisma_suresi", "talep", "takt", "calisma_girdileri")
    return json.dumps({k:a.get(k) for k in fields}, sort_keys=True, ensure_ascii=False)

def pending_valid(pending, a):
    return bool(pending and pending.get("token") == state_token(a))

def confirm_takt(motor, pending, brut, mola, birim, talep):
    if not pending_valid(pending, motor.aktif_hat):
        return {"durum":"hata", "hatalar":["Hat veya üretim koşulları değişti. Yeni bir takt isteği oluştur."]}
    if any(v is None for v in (brut,mola,birim,talep)):
        return {"durum":"hata", "hatalar":["Brüt çalışma süresi, mola süresi (mola yoksa 0), süre birimi ve günlük talep alanlarının tamamını doldur."]}
    if isinstance(talep,bool) or not isinstance(talep,(int,float)) or talep<=0 or not float(talep).is_integer():
        return {"durum":"hata","hatalar":["Günlük talep pozitif tam sayı olmalı."]}
    return motor.arac_takt_hesapla(brut,mola,birim,talep)

class ChatToolGate:
    def __init__(self,motor,pending=None):
        self.motor=motor
        self.a=motor.aktif_hat
        self.pending=deepcopy(pending) if pending_valid(pending,self.a) else None
        self.baseline=deepcopy(self.a)
        self.calls=[]

    def _blocked(self):
        return {"durum":"onay gerekli",
                "mesaj":"Takt hesaplanmadı. Kullanıcı ekrandaki dört üretim girdisini kendisi girip onaylamalı. Onaylanana kadar hat dengeleme veya senaryo aracı çalıştırılamaz."}

    def _request(self,calisma_suresi:float,mola_suresi:float,sure_birimi:str,talep:float)->dict:
        # Model-proposed values are intentionally never stored or trusted.
        self.calls.append("arac_takt_hesapla")
        if not self.a.get("ad"):
            return {"durum":"hata","hatalar":["Önce bir hat yüklenmeli."]}
        if self.a.get("birim")=="birimsiz":
            return {"durum":"hata","hatalar":["Birimsiz Scholl hattında takt hesaplanamaz. Doğrudan hedef çevrim süresi kullan."]}
        # Roll back any balance/other mutations earlier in this same turn,
        # keeping only a successfully defined/loaded line.
        self.a.clear()
        self.a.update(deepcopy(self.baseline))
        self.pending={"token":state_token(self.a)}
        return self._blocked()

    def tools(self):
        def arac_takt_hesapla(calisma_suresi:float,mola_suresi:float,sure_birimi:str,talep:float)->dict:
            """Yeni takt için kullanıcı onay ekranını açar; HESAPLAMA yapmaz.
            Kullanıcı dört bilgiyi açıkça vermediyse önce eksik olanları sor.
            Verilen çalışma ve mola sürelerini aynı birime dönüştürmeden varsayma.
            'onay gerekli' sonucunda kullanıcıya formu doldurmasını söyle; dengeleme çağırma.
            Args:
                calisma_suresi: Kullanıcının belirttiği brüt günlük çalışma süresi.
                mola_suresi: Kullanıcının belirttiği mola süresi (aynı birimde).
                sure_birimi: saniye, dakika veya saat.
                talep: Kullanıcının belirttiği günlük talep, adet.
            """
            return self._request(calisma_suresi,mola_suresi,sure_birimi,talep)
        def protect(fn):
            @wraps(fn)
            def wrapped(*args,**kwargs):
                name=fn.__name__
                if self.pending and name not in READ_TOOLS:
                    return self._blocked()
                result=fn(*args,**kwargs)
                self.calls.append(name)
                if name in LOAD_TOOLS and result.get("durum")=="tamam":
                    self.baseline=deepcopy(self.a)
                return result
            return wrapped
        return [arac_takt_hesapla if f.__name__=="arac_takt_hesapla" else protect(f)
                for f in self.motor.ARACLAR]
