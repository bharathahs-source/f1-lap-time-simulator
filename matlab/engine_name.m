function s = engine_name()
%ENGINE_NAME Which program is running this code (recorded with each result).
    if exist('OCTAVE_VERSION', 'builtin')
        s = ['GNU Octave ' version()];
    else
        s = ['MATLAB ' version()];
    end
end
