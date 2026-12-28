def make_report(names, formats, read):
    return [formats[name].render(read(name)) for name in names]


def mail(names, formats, read):
    return make_report(names, formats, read)


def archive(names, formats, read):
    return make_report(names, formats, read)
