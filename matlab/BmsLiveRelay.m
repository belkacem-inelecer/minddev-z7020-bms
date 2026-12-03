classdef BmsLiveRelay < matlab.System
    % Send each held sample and display the matching physical-board reply.
    properties (Access = private)
        SuiteSubmitted = false
    end

    methods (Access = protected)
        function resetImpl(obj)
            obj.SuiteSubmitted = false;
        end

        function [faultMask, dischargeEnable] = stepImpl(obj, values)
            endpoint = strip(string(getenv("BMS_RELAY_URL")), "right", "/");
            token = getenv("BMS_RELAY_TOKEN");
            assert(startsWith(endpoint, "https://") && ~isempty(token), ...
                "Set BMS_RELAY_URL and BMS_RELAY_TOKEN in MATLAB Online.");
            validateattributes(values, {'numeric'}, {'real','finite','numel',3});
            opts = weboptions("MediaType","application/json","Timeout",20, ...
                "HeaderFields",["Authorization", "Bearer " + string(token)]);
            id = int32(randi(2^31-1));
            sample = struct("id",id,"battery_mv",int32(round(values(1)*1e3)), ...
                "current_ma",int32(round(values(2)*1e3)), ...
                "ntc_uv",int32(round(values(3)*1e6)));
            suiteMode = strcmp(getenv("BMS_RUN_MODE"), "full_suite");
            if suiteMode && obj.SuiteSubmitted
                faultMask = uint32(0);
                dischargeEnable = false;
                return
            end
            if suiteMode
                schedule = write_bms_suite("");
                first = [true; schedule.case_name(2:end) ~= schedule.case_name(1:end-1)];
                sample.suite_phases = table2struct(schedule(first,:));
            end
            webwrite(endpoint + "/sample",jsonencode(sample),opts);
            started = tic;
            while toc(started) < 30
                response = webread(endpoint + "/ack",opts);
                ack = response.ack;
                if suiteMode && isstruct(ack) && ack.id == id && isfield(ack,"suite_queued")
                    obj.SuiteSubmitted = true;
                    faultMask = uint32(0);
                    dischargeEnable = false;
                    return
                end
                if isstruct(ack) && ack.id == id && isfield(ack,"board_reply")
                    faultMask = uint32(ack.fault_mask);
                    dischargeEnable = logical(ack.discharge_enable);
                    return
                end
                pause(0.1)
            end
            error("No matching board reply for sample %d.",id);
        end

        function [a,b] = getOutputSizeImpl(~)
            a = [1 1];
            b = [1 1];
        end

        function [a,b] = getOutputDataTypeImpl(~)
            a = "uint32";
            b = "logical";
        end

        function [a,b] = isOutputComplexImpl(~)
            a = false;
            b = false;
        end

        function [a,b] = isOutputFixedSizeImpl(~)
            a = true;
            b = true;
        end
    end
end
