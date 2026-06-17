# 延迟导入以避免循环依赖
def get_MC():
    from EM.MC import get_MC as _get_MC
    return _get_MC()

def get_MS():
    from EM.MS import get_MS as _get_MS
    return _get_MS()

def get_CS():
    from EM.CS import get_CS as _get_CS
    return _get_CS()

def get_DP():
    from EM.DP import get_DP as _get_DP
    return _get_DP()

def get_ES():
    from EM.ES import get_ES as _get_ES
    return _get_ES()

def get_ED():
    from EM.ED import get_ED as _get_ED
    return _get_ED()

def get_MD():
    from EM.MD import get_MD as _get_MD
    return _get_MD()
